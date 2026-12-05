// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#ifdef __APPLE__
void configureMacEditMenu();
#else
inline void configureMacEditMenu() {}
#endif
