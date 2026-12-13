#!/usr/bin/env python3
"""Validate MiniStatsApp RHMI XML, manifest, ZIPs, toolbarHmiState, 1:1 raAction rules, and fake-root install/uninstall."""
import re
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MINI_STATS_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / "toolchain"))
from stats_app_resources import generate  # noqa: E402


def test_resources_and_xml() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        generate(out)

        # 1. Manifest checks
        man = ET.fromstring((out / "MiniStatsApp.manifest").read_bytes())
        assert man.findtext("name") == "MiniStatsApp"
        assert man.findtext("file") == "{pluginDir}/MiniStatsApp"
        conn = man.find("config/dependencies/pluginAppConnector")
        assert conn is not None and conn.findtext("id") == "214"
        assert conn.findtext("asyncCallbacks") == "yes"
        params = man.find("config/parameters")
        assert params.findtext("DescFile") == "{pluginDir}/MiniStatsApp.xml"
        assert params.findtext("TextDBFile") == "{pluginDir}/MiniStatsApp_ALL_Texts.zip"
        assert params.findtext("ImageDBFile") == "{pluginDir}/MiniStatsApp_ALL_Images.zip"

        # 2. XML checks
        xml_root = ET.fromstring((out / "MiniStatsApp.xml").read_bytes())
        app = xml_root.find("pluginApp")
        assert app is not None
        assert app.attrib["applicationType"] == "OnlineServices"
        assert app.attrib["applicationWeight"] == "220"
        assert app.attrib["entryButtonFocusID"] == "32755"  # zero collision with 32751/32754

        hmi_actions = {}
        ra_actions = set()
        for a in app.findall("actions/*"):
            aid = int(a.attrib["id"])
            if a.tag == "hmiAction":
                assert aid not in hmi_actions and aid not in ra_actions
                hmi_actions[aid] = int(a.attrib["target"])
            elif a.tag == "raAction":
                assert aid not in ra_actions and aid not in hmi_actions
                ra_actions.add(aid)

        # Confirm Clear State 15 must NOT be directly reachable via any hmiAction!
        assert 15 not in hmi_actions.values(), "State 15 must only open via focusEvent after live interlock"

        models = {}
        text_ids_used = set()
        image_ids_used = set()
        for m in app.findall("models/*"):
            mid = int(m.attrib["id"])
            assert mid not in models, f"duplicate model id {mid}"
            models[mid] = m.tag
            if m.tag == "textIdModel":
                text_ids_used.add(int(m.attrib["textId"]))
            if m.tag == "imageIdModel":
                image_ids_used.add(int(m.attrib["imageId"]))

        expected_img_ids = {58001, 58011, 58012, 58013, 58014, 58015}
        assert image_ids_used == expected_img_ids, f"unexpected imageIds {sorted(image_ids_used)}"

        events = {}
        for ev in app.findall("events/*"):
            eid = int(ev.attrib["id"])
            assert eid not in events
            events[eid] = int(ev.attrib["target"])
        assert events[95] == 15
        assert events[96] == 16
        assert hmi_actions[106] == 16
        list_model = app.find("models/raListModel[@id='550']")
        assert list_model is not None and list_model.attrib.get("modelType") == "HeaderAndDetail"

        states = {}
        comp_ids = set()
        ra_usage = {}
        for st in app.findall("hmiStates/*"):
            assert st.tag in ("hmiState", "toolbarHmiState"), f"unexpected state tag {st.tag}"
            sid = int(st.attrib["id"])
            assert sid not in states, f"duplicate state id {sid}"
            states[sid] = st
            assert int(st.attrib["textModel"]) in models
            all_comps = (
                list(st.findall("components/*"))
                + list(st.findall("optionComponents/*"))
                + list(st.findall("toolbarComponents/*"))
            )
            for c in all_comps:
                cid = int(c.attrib["id"])
                assert cid not in comp_ids, f"duplicate component id {cid}"
                comp_ids.add(cid)
                for m_attr in ("model", "textModel", "imageModel", "tooltipModel"):
                    if m_attr in c.attrib:
                        assert int(c.attrib[m_attr]) in models, f"dangling {m_attr}={c.attrib[m_attr]}"
                for a_attr in ("action", "selectAction"):
                    if a_attr in c.attrib:
                        aid = int(c.attrib[a_attr])
                        assert aid in hmi_actions or aid in ra_actions, f"dangling {a_attr}={aid}"
                        if aid in ra_actions:
                            ra_usage[aid] = ra_usage.get(aid, 0) + 1

        # Main State 10 must be <toolbarHmiState> with 5 left-rail buttons (4 selectAction pages + 1 console)
        assert states[10].tag == "toolbarHmiState"
        tb_btns = states[10].findall("toolbarComponents/button")
        assert len(tb_btns) == 5, f"expected 5 toolbar buttons, got {len(tb_btns)}"
        # Console button (last) must NOT have selectAction so scrolling past never jumps out of canvas!
        assert "selectAction" not in tb_btns[-1].attrib
        assert int(tb_btns[-1].attrib["action"]) == 104

        # State 16 must be native scrollable HeaderAndDetail list with NO click action on <list>
        assert 16 in states and states[16].tag == "hmiState"
        assert states[16].attrib.get("parentId") == "14"
        st16_list = states[16].find("components/list[@id='753']")
        assert st16_list is not None
        assert st16_list.attrib.get("model") == "550"
        assert "action" not in st16_list.attrib, "State 16 <list> must omit action for safe no-op click"
        st16_btn = states[16].find("components/button[@id='751']")
        assert st16_btn is not None and st16_btn.attrib.get("action") == "215" and st16_btn.attrib.get("model") == "508"
        st14_dtc_btn = states[14].find("components/button[@id='612']")
        assert st14_dtc_btn is not None and st14_dtc_btn.attrib.get("action") == "106" and st14_dtc_btn.attrib.get("model") == "507"

        # STRICT 1:1 <raAction> binding check across action + selectAction!
        for aid in ra_actions:
            assert ra_usage.get(aid, 0) == 1, f"raAction {aid} bound {ra_usage.get(aid, 0)} times (must be 1)"

        # Verify every raAction in XML is registered in mini_stats_app.cpp!
        cpp_text = (ROOT / "src" / "mini_stats_app.cpp").read_text(encoding="utf-8")
        ids_text = (ROOT / "src" / "stats_ids.hpp").read_text(encoding="utf-8")
        enum_map = {
            m.group(1): int(m.group(2))
            for m in re.finditer(r"(kAct\w+)\s*=\s*(\d+)", ids_text)
        }
        reg_acts = {
            enum_map[m.group(1)]
            for m in re.finditer(r"regAction\(self,\s*(kAct\w+)", cpp_text)
        }
        assert reg_acts == ra_actions, f"XML raActions {sorted(ra_actions)} != C++ registered {sorted(reg_acts)}"
        state_map = {
            m.group(1): int(m.group(2))
            for m in re.finditer(r"(kState\w+)\s*=\s*(\d+)", ids_text)
        }
        reg_states = {
            state_map[m.group(1)]
            for m in re.finditer(r"regStateFocus\(self,\s*(kState\w+)", cpp_text)
        }
        assert reg_states == set(states.keys()), f"XML states {sorted(states.keys())} != C++ focus handlers {sorted(reg_states)}"

        # Verify no synchronous updateModel inside appOnInit()
        init_match = re.search(r"bool appOnInit\(bmw::PluginApp\* self\)\s*\{(.*?)\n\}", cpp_text, re.S)
        assert init_match is not None
        init_code = re.sub(r"//[^\n]*", "", init_match.group(1))
        assert "updateModel" not in init_code, "FORBIDDEN: synchronous updateModel in appOnInit()"

        # 3. ZIP integrity checks
        with zipfile.ZipFile(out / "MiniStatsApp_ALL_Images.zip") as zi:
            expected_pngs = sorted(f"{iid}.png" for iid in expected_img_ids)
            assert sorted(zi.namelist()) == expected_pngs, f"Images.zip mismatch: {zi.namelist()}"
            for fn in expected_pngs:
                png = zi.read(fn)
                assert png[:8] == b"\x89PNG\r\n\x1a\n"

        with zipfile.ZipFile(out / "MiniStatsApp_ALL_Texts.zip") as zt:
            names = set(zt.namelist())
            assert {"zh-CN.txt", "zh-cn.txt", "en-US.txt"} <= names
            for nm in names:
                content = zt.read(nm).decode("utf-8")
                tids = {int(line.split("=", 1)[0]) for line in content.splitlines() if "=" in line}
                assert text_ids_used <= tids, f"{nm} missing text IDs {text_ids_used - tids}"

    print("[PASS] test_resources_and_xml (manifest, toolbarHmiState, 1:1 raAction, C++ handler sync, 6 icons ZIP)")


def test_fake_root_install_roundtrip() -> None:
    tar_path = MINI_STATS_ROOT / "build" / "MiniStatsApp.tar"
    assert tar_path.exists(), f"missing {tar_path}; build MiniStatsApp.tar first"

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        fake_root = base / "root"
        (fake_root / "opt/hmi/lib").mkdir(parents=True)
        (fake_root / "var/local/data/MiniStatsApp").mkdir(parents=True)
        guard_file = fake_root / "var/local/data/MiniStatsApp/app-guard"
        guard_file.write_text("2\n", encoding="utf-8")

        pkg_dir = base / "unpack"
        pkg_dir.mkdir()
        with tarfile.open(tar_path) as tf:
            tf.extractall(pkg_dir)

        env = {"PATH": "/usr/bin:/bin", "MSTATS_ROOT": str(fake_root)}
        app_pkg = pkg_dir / "MiniStatsApp"
        subprocess.run(["sh", str(app_pkg / "install.sh")], cwd=app_pkg, env=env, check=True)

        dest = fake_root / "opt/hmi/data/ro/Plugins/MiniStatsApp"
        assert (dest / "libMiniStatsApp.so").is_file()
        assert (dest / "libMiniStatsApp.so").stat().st_mode & 0o111
        assert (dest / "MiniStatsApp.manifest").is_file()
        assert (dest / "MiniStatsApp.xml").is_file()
        assert not guard_file.exists(), "install.sh must reset crash guard"

        # Uninstall keeping data
        (fake_root / "var/local/data/MiniStatsApp/mini-stats-app.log").write_text("log\n", encoding="utf-8")
        subprocess.run(["sh", str(app_pkg / "uninstall.sh")], cwd=app_pkg, env=env, check=True)
        assert not dest.exists()
        assert (fake_root / "var/local/data/MiniStatsApp/mini-stats-app.log").exists()

        # Re-install and uninstall --purge
        subprocess.run(["sh", str(app_pkg / "install.sh")], cwd=app_pkg, env=env, check=True)
        assert dest.is_dir()
        subprocess.run(["sh", str(app_pkg / "uninstall.sh"), "--purge"], cwd=app_pkg, env=env, check=True)
        assert not dest.exists()
        assert not (fake_root / "var/local/data/MiniStatsApp").exists()

    print("[PASS] test_fake_root_install_roundtrip (install + guard reset + uninstall + purge)")


if __name__ == "__main__":
    test_resources_and_xml()
    test_fake_root_install_roundtrip()
    print("ALL RESOURCE & PACKAGING TESTS PASSED")
