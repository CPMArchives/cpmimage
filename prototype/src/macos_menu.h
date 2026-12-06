// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#ifdef __APPLE__
void configureMacEditMenu();
void registerMacMenuCommand(const char *menu, const char *title, char key);
bool macMenuAnchor(const char *menu, int *x, int *y);
bool openMacMenu(const char *menu);
#else
inline void configureMacEditMenu() {}
inline void registerMacMenuCommand(const char *, const char *, char) {}
inline bool macMenuAnchor(const char *, int *, int *) { return false; }
inline bool openMacMenu(const char *) { return false; }
#endif
