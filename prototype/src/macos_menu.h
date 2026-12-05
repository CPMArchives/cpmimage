// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#ifdef __APPLE__
void configureMacEditMenu();
void registerMacMenuCommand(const char *menu, const char *title, char key);
#else
inline void configureMacEditMenu() {}
inline void registerMacMenuCommand(const char *, const char *, char) {}
#endif
