// SPDX-License-Identifier: GPL-3.0-or-later
#include "macos_menu.h"
#import <AppKit/AppKit.h>
#include <cassert>

int main() {
    @autoreleasepool {
        configureMacEditMenu();
        assert([NSUserDefaults.standardUserDefaults boolForKey:@"NSDisabledDictationMenuItem"]);
        assert([NSUserDefaults.standardUserDefaults boolForKey:@"NSDisabledCharacterPaletteMenuItem"]);
        NSMenu *main = [[NSMenu alloc] initWithTitle:@"Main"];
        NSMenuItem *edit = [[NSMenuItem alloc] initWithTitle:@"Edit" action:nil keyEquivalent:@""];
        NSMenu *menu = [[NSMenu alloc] initWithTitle:@"Edit"];
        edit.submenu = menu;
        NSMenuItem *rename = [menu addItemWithTitle:@"Rename…" action:NSSelectorFromString(@"renameFile:") keyEquivalent:@""];
        [main addItem:edit];
        [menu addItemWithTitle:@"System item" action:@selector(startDictation:) keyEquivalent:@""];
        [menu addItemWithTitle:@"System item" action:@selector(orderFrontCharacterPalette:) keyEquivalent:@""];
        NSMenuItem *autofill = [[NSMenuItem alloc] initWithTitle:@"Localized title" action:nil keyEquivalent:@""];
        autofill.submenu = [[NSMenu alloc] initWithTitle:@""];
        [autofill.submenu addItemWithTitle:@"Contact" action:NSSelectorFromString(@"autoFillContact:") keyEquivalent:@""];
        [menu addItem:autofill];
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidBeginTrackingNotification object:main];
        assert(main.numberOfItems == 1 && [main itemAtIndex:0] == edit);
        assert(menu.numberOfItems == 1 && [menu itemAtIndex:0] == rename);
        // Also remove lazily populated native submenus without removing Edit.
        NSMenuItem *late = [[NSMenuItem alloc] initWithTitle:@"Localized title" action:nil keyEquivalent:@""];
        [menu addItem:late];
        late.submenu = [[NSMenu alloc] initWithTitle:@""];
        NSMenuItem *child = [[NSMenuItem alloc] initWithTitle:@"Contact" action:nil keyEquivalent:@""];
        child.identifier = @"com.apple.AutoFill.contact";
        [late.submenu addItem:child];
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidBeginTrackingNotification object:main];
        assert(main.numberOfItems == 1 && menu.numberOfItems == 1);
        registerMacMenuCommand("Edit","Rename…",'R');
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidBeginTrackingNotification object:main];
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidBeginTrackingNotification object:menu];
        assert(rename.attributedTitle.length>0);
        NSEvent *event=[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:0 timestamp:0 windowNumber:0 context:nil characters:@"r" charactersIgnoringModifiers:@"r" isARepeat:NO keyCode:15];
        id target=nil;SEL action=nullptr;
        assert([menu.delegate menuHasKeyEquivalent:menu forEvent:event target:&target action:&action]);
        assert(target && action);
        rename.enabled=NO;
        assert(![menu.delegate menuHasKeyEquivalent:menu forEvent:event target:&target action:&action]);
        rename.enabled=YES;
        NSEvent *modified=[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:NSEventModifierFlagCommand timestamp:0 windowNumber:0 context:nil characters:@"r" charactersIgnoringModifiers:@"r" isARepeat:NO keyCode:15];
        assert(![menu.delegate menuHasKeyEquivalent:menu forEvent:modified target:&target action:&action]);
        NSMenuItem *system=[menu addItemWithTitle:@"System Tracks" action:nil keyEquivalent:@""];
        system.submenu=[[NSMenu alloc] initWithTitle:@"System Tracks"];
        [system.submenu addItemWithTitle:@"View Reserved System Tracks…" action:NSSelectorFromString(@"viewTracks:") keyEquivalent:@""];
        registerMacMenuCommand("Edit","System Tracks",'S');registerMacMenuCommand("System Tracks","View Reserved System Tracks…",'V');
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidBeginTrackingNotification object:menu];
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidBeginTrackingNotification object:system.submenu];
        NSEvent *view=[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:0 timestamp:0 windowNumber:0 context:nil characters:@"v" charactersIgnoringModifiers:@"v" isARepeat:NO keyCode:9];
        assert([system.submenu.delegate menuHasKeyEquivalent:system.submenu forEvent:view target:&target action:&action]);
        assert(![menu.delegate menuHasKeyEquivalent:menu forEvent:event target:&target action:&action]);
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidEndTrackingNotification object:system.submenu];
        assert([menu.delegate menuHasKeyEquivalent:menu forEvent:event target:&target action:&action]);
        [NSNotificationCenter.defaultCenter postNotificationName:NSMenuDidEndTrackingNotification object:menu];
        assert(![menu.delegate menuHasKeyEquivalent:menu forEvent:event target:&target action:&action]);
    }
}
