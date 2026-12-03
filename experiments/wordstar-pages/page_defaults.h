// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdlib>
// The adapter validates each value before exporting it into the worker's private
// environment. These values are fallback defaults; dot commands override them.
inline int workbenchPageDefault(const char *name, int fallback) {
    const char *value=std::getenv(name);if(!value)return fallback;
    char *end=nullptr;const long number=std::strtol(value,&end,10);
    return end && *end=='\0' && number>=0 && number<=25920 ? int(number) : fallback;
}
