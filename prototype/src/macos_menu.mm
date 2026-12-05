// SPDX-License-Identifier: GPL-3.0-or-later
#include "macos_menu.h"
#import <AppKit/AppKit.h>

namespace {
bool unwantedItem(NSMenuItem *item) {
    NSString *action = NSStringFromSelector(item.action);
    NSString *identifier = item.identifier;
    if (action && [action rangeOfString:@"autofill" options:NSCaseInsensitiveSearch].location != NSNotFound)
        return true;
    if (identifier && [identifier rangeOfString:@"autofill" options:NSCaseInsensitiveSearch].location != NSNotFound)
        return true;
    if (item.action == @selector(startDictation:) || item.action == @selector(orderFrontCharacterPalette:))
        return true;
    // Some macOS releases give the AutoFill parent no action/identifier.
    // Recognize it through the native actions of its children, not its title.
    bool matchedChild = false;
    for (NSMenuItem *child in item.submenu.itemArray) {
        if (child.separatorItem) continue;
        if (!unwantedItem(child)) return false;
        matchedChild = true;
    }
    return matchedChild;
}

void cleanMenu(NSMenu *menu, bool trimSeparator = false) {
    for (NSMenuItem *item in [menu.itemArray copy]) {
        if (unwantedItem(item)) [menu removeItem:item];
        else if (item.submenu) cleanMenu(item.submenu);
    }
    // AppKit can leave its separator behind after the injected items disappear.
    while (trimSeparator && menu.itemArray.lastObject.isSeparatorItem)
        [menu removeItem:menu.itemArray.lastObject];
}
}

void configureMacEditMenu() {
    @autoreleasepool {
        // A volatile, process-only override: never change user/system preferences.
        NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
        NSMutableDictionary *arguments = [[defaults volatileDomainForName:NSArgumentDomain] mutableCopy];
        if (!arguments) arguments = [NSMutableDictionary dictionary];
        arguments[@"NSDisabledDictationMenuItem"] = @YES;
        arguments[@"NSDisabledCharacterPaletteMenuItem"] = @YES;
        [defaults setVolatileDomain:arguments forName:NSArgumentDomain];

        // Keep the block observers for the application lifetime. AppKit may add
        // items lazily or rebuild menus when Workbench switches image tabs.
        NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
        [center addObserverForName:NSMenuDidAddItemNotification object:nil queue:nil
                       usingBlock:^(NSNotification *notification) {
            NSMenu *menu = notification.object;
            // Defer until AppKit has finished attaching/populating submenus.
            dispatch_async(dispatch_get_main_queue(), ^{
                NSMenu *root = menu;
                while (root.supermenu) root = root.supermenu;
                cleanMenu(root);
            });
        }];
        [center addObserverForName:NSMenuDidBeginTrackingNotification object:nil queue:nil
                       usingBlock:^(NSNotification *notification) {
            cleanMenu(notification.object, true);
        }];
    }
}
