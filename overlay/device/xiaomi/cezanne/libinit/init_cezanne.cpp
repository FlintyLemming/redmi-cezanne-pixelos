/*
 * SPDX-FileCopyrightText: The LineageOS Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include <android-base/properties.h>
#define _REALLY_INCLUDE_SYS__SYSTEM_PROPERTIES_H_
#include <sys/_system_properties.h>
#include <sys/sysinfo.h>

#include <cstring>
#include <string>

#include "vendor_init.h"

using android::base::GetProperty;

namespace {

void property_override(const std::string& prop, const std::string& value, bool add = true) {
    auto pi = const_cast<prop_info*>(__system_property_find(prop.c_str()));
    if (pi != nullptr) {
        __system_property_update(pi, value.c_str(), value.size());
    } else if (add) {
        __system_property_add(prop.c_str(), prop.size(), value.c_str(), value.size());
    }
}

void set_ro_build_prop(const std::string& prop, const std::string& value, bool product = false) {
    static const char* const kPropPartitions[] = {
        "", "bootimage.", "odm.", "odm_dlkm.", "product.",
        "system.", "system_dlkm.", "system_ext.", "vendor.", "vendor_dlkm.",
    };

    for (const char* part : kPropPartitions) {
        std::string prop_name = product ? (std::string("ro.product.") + part + prop)
                                        : (std::string("ro.") + part + "build." + prop);
        property_override(prop_name, value, false);
    }
}

void load_dalvik_properties() {
    struct sysinfo sys;
    if (sysinfo(&sys) != 0) {
        return;
    }

    const uint64_t total_ram = static_cast<uint64_t>(sys.totalram) * sys.mem_unit;
    if (total_ram >= 7ull * 1024 * 1024 * 1024) {
        // 8GB RAM (phone-xhdpi-8192-dalvik-heap.mk)
        property_override("dalvik.vm.heapstartsize", "24m");
        property_override("dalvik.vm.heapgrowthlimit", "256m");
        property_override("dalvik.vm.heapsize", "512m");
        property_override("dalvik.vm.heaptargetutilization", "0.46");
        property_override("dalvik.vm.heapminfree", "8m");
        property_override("dalvik.vm.heapmaxfree", "48m");
    } else {
        // 6GB RAM (phone-xhdpi-6144-dalvik-heap.mk)
        property_override("dalvik.vm.heapstartsize", "16m");
        property_override("dalvik.vm.heapgrowthlimit", "256m");
        property_override("dalvik.vm.heapsize", "512m");
        property_override("dalvik.vm.heaptargetutilization", "0.5");
        property_override("dalvik.vm.heapminfree", "8m");
        property_override("dalvik.vm.heapmaxfree", "32m");
    }
}

}  // namespace

void vendor_process_bootenv() {
    const std::string device = "cezanne";
    const std::string model = "M2006J10C";
    const std::string marketname = "Redmi K30 Ultra";

    set_ro_build_prop("device", device, true);
    set_ro_build_prop("model", model, true);
    set_ro_build_prop("name", device, true);
    set_ro_build_prop("marketname", marketname, true);
    set_ro_build_prop("product", device, false);

    property_override("ro.product.marketname", marketname);
    property_override("ro.product.vendor.marketname", marketname);
    property_override("ro.product.odm.marketname", marketname);

    const std::string hwversion = GetProperty("ro.boot.hwversion", "");
    if (!hwversion.empty()) {
        property_override("ro.boot.hardware.revision", hwversion);
    }

    property_override("persist.vendor.camera.model", model);
    load_dalvik_properties();
}

void vendor_load_properties() {
#if __ANDROID_API__ < 36
    vendor_process_bootenv();
#endif
}
