#ifndef MINI_STATS_PROTO_H
#define MINI_STATS_PROTO_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* MOST Diagnosis Tunnel constants (verified on 2021 MINI F56 JCW EntryNav2 202005181837) */
#define STATS_MOST_FBLOCK       0x06u
#define STATS_MOST_INST         0xF0u
#define STATS_MOST_FKT          0x050u
#define STATS_MOST_OP_START     0x00u
#define STATS_MOST_SOURCE_HU    0x63u
#define STATS_MOST_ROUTINE_DIAG 0x0F0Bu

/* Exchange return codes */
#define STATS_ERR_LINK          (-1)  /* transport error or policy violation */
#define STATS_ERR_NRC           (-2)  /* negative UDS response (see *nrc_out) */
#define STATS_ERR_TIMEOUT       (-3)  /* deadline expired */
#define STATS_ERR_BUSY          (-4)  /* NRC 0x21 busyRepeatRequest */

/* Fixed 6-ECU whitelist verified on 2021 MINI F56 JCW */
#define STATS_ECU_COUNT         6
#define STATS_MAX_DTCS_PER_ECU  32

typedef enum {
    STATS_ECU_DME   = 0, /* 0x12 */
    STATS_ECU_EGS   = 1, /* 0x18 */
    STATS_ECU_DSC   = 2, /* 0x29 */
    STATS_ECU_BDC   = 3, /* 0x40 */
    STATS_ECU_KOMBI = 4, /* 0x60 */
    STATS_ECU_HU    = 5  /* 0x63 */
} StatsEcuIndex;

typedef struct {
    uint8_t     addr;
    const char *short_name;
    const char *cn_name;
    unsigned    dtc_timeout_ms;
} StatsEcuMeta;

typedef struct {
    uint32_t code;    /* 24-bit BMW/UDS DTC */
    uint8_t  status;  /* UDS DTC status mask byte */
} StatsDtcEntry;

/* Read-only OBD/UDS allowlist:
 *   - 0x01 <pid>            (len == 2)
 *   - 0x22 <hi> <lo>        (len == 3)
 *   - 0x19 0x01|0x02 <mask> (len == 3)
 * Everything else (0x10, 0x14, 0x27, 0x2E, 0x31, 0x34..) is strictly rejected.
 */
int stats_is_readonly_req(const uint8_t *req, size_t len);

/* Clear-DTC path allowlist (ONLY usable inside stats_clear_ecu_dtc after interlocks pass):
 *   - 0x14 0xFF 0xFF 0xFF   (len == 4)
 *   - 0x10 0x03             (len == 2, extended session if NRC 22/7E)
 *   - 0x10 0x01             (len == 2, mandatory restore to default session)
 */
int stats_is_clear_flow_req(const uint8_t *req, size_t len);

/* Whitelisted single-ECU address check (0x12, 0x18, 0x29, 0x40, 0x60, 0x63).
 * Returns index 0..5, or -1 if not whitelisted (broadcast 0xDF etc. rejected).
 */
int stats_ecu_index_by_addr(uint8_t addr);
const StatsEcuMeta *stats_ecu_meta(int idx);

/* Monotonic clock in milliseconds. */
uint64_t stats_mono_ms(void);

/* Format bytes as uppercase hex ("AA BB CC"). */
void stats_format_hex(const uint8_t *buf, size_t len, char *out, size_t out_cap);

/* MOST Diagnosis Tunnel framing:
 *   allow_clear_flow == 0: enforces stats_is_readonly_req()
 *   allow_clear_flow != 0: additionally permits stats_is_clear_flow_req()
 * Always enforces whitelisted single-ECU address.
 */
size_t stats_most_frame(uint8_t ecu, const uint8_t *req, size_t req_len,
                        int allow_clear_flow, uint8_t *out, size_t out_cap);

/* Parse MOST 0x06/0xF0 Fkt 0x050 reply payload:
 *   1           : positive tunnel response (sets *inner_out, *inner_len_out, optional *ecu_out)
 *   STATS_ERR_NRC (-2) : tunnel routine refused (7F 31 <nrc>, sets *nrc_out)
 *   0           : unrelated / malformed message
 */
int stats_most_parse(const uint8_t *msg, size_t msg_len,
                     uint8_t *ecu_out,
                     const uint8_t **inner_out, size_t *inner_len_out,
                     uint8_t *nrc_out);

/* Parse UDS 59 02 <availMask> [DTC3 status1]... reply.
 * Returns stored count (>=0), or -1 if malformed.
 */
int stats_parse_dtc_list(const uint8_t *reply, size_t reply_len,
                         uint8_t *avail_mask_out,
                         size_t *total_count_out,
                         size_t *active_count_out,
                         StatsDtcEntry *entries, size_t max_entries);

/* Decode BMW UDS 0x22 DID payload (bytes AFTER 62 <hi> <lo>).
 * Automatically masks off-engine 0xFF / 0xFFFF sentinels (returns 0).
 */
int stats_decode_bmw_did(uint8_t ecu, uint16_t did,
                         const uint8_t *payload, size_t payload_len,
                         double *val_out);

/* Decode OBD-II Mode 01 PID payload (bytes AFTER 41 <pid>).
 * For multi-value PIDs:
 *   01 01 (readiness): use stats_decode_obd_readiness()
 *   01 34 (wideband O2): val_out = current in mA, aux_out = lambda ratio
 *   01 15 (rear O2 B1S2): val_out = voltage in V
 *   01 9D (engine fuel rate): val_out = g/s
 *   01 9E (exhaust gas mass flow): val_out = kg/h
 * Returns 1 if decoded and valid, 0 if invalid/sentinel.
 */
int stats_decode_obd_pid(uint8_t pid,
                         const uint8_t *payload, size_t payload_len,
                         int engine_running,
                         double *val_out, double *aux_out);

/* Decode OBD Mode 01 PID 01 (MIL + readiness monitors, spark ignition).
 * Returns 1 if valid (payload_len >= 4).
 * ready_mask / supported_mask bit order (8 monitors):
 *   bit 0: Misfire
 *   bit 1: Fuel System
 *   bit 2: Comprehensive Component
 *   bit 3: Catalyst
 *   bit 4: Oxygen Sensor
 *   bit 5: Oxygen Sensor Heater
 *   bit 6: EVAP System
 *   bit 7: VVT / EGR
 */
int stats_decode_obd_readiness(const uint8_t *payload, size_t payload_len,
                               int *mil_on_out,
                               uint8_t *obd_dtc_count_out,
                               uint8_t *supported_mask_out,
                               uint8_t *ready_mask_out);

#ifdef __cplusplus
}
#endif

#endif /* MINI_STATS_PROTO_H */
