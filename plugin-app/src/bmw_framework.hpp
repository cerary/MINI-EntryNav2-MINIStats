// Minimal EntryNav2 RHMI PluginApp framework declarations (C++98).
// Verified against EntryNav2 firmware 202005181837 libAppFramework.A.so & libCoreFramework.A.so.
#ifndef MINI_STATS_BMW_FRAMEWORK_HPP
#define MINI_STATS_BMW_FRAMEWORK_HPP

#include <stddef.h>

namespace bmw {
class IDispatcher;
class Bundle;
class Runnable;

class Parcel {
public:
    bool readBool(bool& out) const;          // _ZNK3bmw6Parcel8readBoolERb
    bool readInt32(int& out) const;          // _ZNK3bmw6Parcel9readInt32ERi
};

enum RHMIInterfaceVersion { RHMI_INTERFACE_VERSION_1 = 1 };

template <typename T> class BasicString {
public:
    BasicString(const T* s);                 // _ZN3bmw11BasicStringIcEC1EPKc / EtEC1EPKt
    BasicString(const BasicString& other);
    ~BasicString();
    const T* raw() const { return m_data; }
private:
    T* m_data;
};

// bmw::Variant / IObjectContainer ABI verified from libCoreFramework.A.so & libAppFramework.A.so:
//   - Variant (4 bytes on ARMv7): VariantContainer* m_content;
//   - VariantContainer vtable: [0] D1 dtor, [1] D0 deleting dtor, [2] type() const, [3] clone() const
//   - WStringContainer: vptr at +0x00, BasicString<unsigned short> at +0x04, type() == 0x25.
class VariantContainer {
public:
    virtual ~VariantContainer() {}
    virtual unsigned type() const { return 0u; }
    virtual VariantContainer* clone() const { return NULL; }
};

class WStringContainer : public VariantContainer {
public:
    BasicString<unsigned short> value;
    explicit WStringContainer(const unsigned short* u16) : value(u16) {}
    virtual ~WStringContainer() {}
    virtual unsigned type() const { return 0x25u; }
    virtual VariantContainer* clone() const {
        return new WStringContainer(value.raw());
    }
};

class Variant {
public:
    Variant() : m_content(NULL) {}
    explicit Variant(VariantContainer* content) : m_content(content) {}
    ~Variant();                              // _ZN3bmw7VariantD1Ev
    Variant& operator=(const Variant& other); // _ZN3bmw7VariantaSERKS0_
private:
    Variant(const Variant&);                 // non-copyable by value; assign via operator=
    VariantContainer* m_content;
};

// bmw::Map<unsigned int, bmw::Variant> layout verified from libCoreFramework.A.so:
//   24 bytes (0x18) on ARMv7; m_hashSize MUST be non-zero (17) and m_blockSize=10.
//   Cleanup is performed by bmw::DataTableBase::clear() (_ZN3bmw13DataTableBase5clearEv).
template <typename K, typename V> class Map {
public:
    Map()
        : m_hashTable(NULL),
          m_hashSize(17u),
          m_count(0u),
          m_freeList(NULL),
          m_blocks(NULL),
          m_blockSize(10u) {}
    V& operator[](const K& key);             // _ZN3bmw3MapIjNS_7VariantEEixERKj
private:
    void*    m_hashTable;
    unsigned m_hashSize;
    unsigned m_count;
    void*    m_freeList;
    void*    m_blocks;
    unsigned m_blockSize;
};

// bmw::DataTableBase layout verified from libCoreFramework.A.so:
//   8 bytes on ARMv7: +0x00 Map<unsigned int, Variant>* m_columns, +0x04 unsigned m_numCols.
//   at(row, col) indexes m_columns[col][row].
class DataTableBase {
public:
    DataTableBase(Map<unsigned int, Variant>* columns, unsigned numCols); // _ZN3bmw13DataTableBaseC1EPNS_3MapIjNS_7VariantEEEj
    void clear();                            // _ZN3bmw13DataTableBase5clearEv
    unsigned rows() const;                   // _ZNK3bmw13DataTableBase4rowsEv
    unsigned columns() const;                // _ZNK3bmw13DataTableBase7columnsEv
private:
    Map<unsigned int, Variant>* m_columns;
    unsigned                    m_numCols;
};

// bmw::Image layout verified from libCoreFramework.A.so:
//   +0 BasicString<char>, +4 BufferStream (vptr + 5 words); 28 bytes.
// No exported ~Image(), so destroyImage() invokes both member destructors explicitly.
class BufferStream {
public:
    ~BufferStream();                         // _ZN3bmw12BufferStreamD1Ev
};

class Image {
public:
    Image(const unsigned char* data, unsigned size); // _ZN3bmw5ImageC1EPKhj
private:
    unsigned char m_storage[64];
};

class TextID {
public:
    explicit TextID(unsigned id);            // _ZN3bmw6TextIDC1Ej
private:
    unsigned m_id, m_type;
};

template <typename R, typename A1, typename A2, typename A3, typename A4> struct Delegate {
    void* object;
    R (*stub)(void* object, A1 a1);
};
typedef Delegate<bool, const Parcel&, void, void, void> ActionDelegate;

const size_t kPluginAppStorage = 0x200;

class PluginApp {
public:
    PluginApp(IDispatcher& dispatcher, BasicString<char> name, unsigned major, unsigned minor,
              RHMIInterfaceVersion rhmi, const Bundle& params, const Bundle& config);
    void post(Runnable* runnable, unsigned delayMs);
    void updateModel(unsigned modelId, const Image& image);
    void updateModel(unsigned modelId, bool value);
    void updateModel(unsigned modelId, const TextID& text);
    void updateModel(unsigned modelId, const char* text);
    void updateModel(unsigned modelId, const BasicString<unsigned short>& text);
    void updateModel(unsigned modelId, const DataTableBase& table);
    void addHandler(unsigned actionId, const ActionDelegate& handler);
    void addHandler(unsigned stateId, unsigned eventId, const ActionDelegate& handler);
    void triggerEvent(unsigned eventId);
    bool onInit();
    void onFinalize();
private:
    unsigned char m_storage[kPluginAppStorage];
};
} // namespace bmw

namespace mstats {
enum { kSlotOnError = 21, kSlotOnInit = 22, kSlotOnFinalize = 23, kVtblSlots = 34 };
#if defined(__arm__)
typedef char mstats_check_variant_size[(sizeof(bmw::Variant) == 4) ? 1 : -1];
typedef char mstats_check_wstring_container_size[(sizeof(bmw::WStringContainer) == 8) ? 1 : -1];
typedef char mstats_check_map_size[(sizeof(bmw::Map<unsigned int, bmw::Variant>) == 24) ? 1 : -1];
typedef char mstats_check_datatable_size[(sizeof(bmw::DataTableBase) == 8) ? 1 : -1];
#endif
} // namespace mstats

#endif // MINI_STATS_BMW_FRAMEWORK_HPP
