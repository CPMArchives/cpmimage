// SPDX-License-Identifier: GPL-3.0-or-later
#include "macos_menu.h"
#import <AppKit/AppKit.h>
#import <objc/runtime.h>

static NSMutableDictionary<NSString *, NSMutableDictionary<NSString *, NSString *> *> *menuCommands;
static char menuDelegateAssociation;
static __weak NSMenu *activeAccessMenu;

@interface WBMenuAccessDelegate : NSObject <NSMenuDelegate>
@property(nonatomic, weak) id<NSMenuDelegate> original;
@property(nonatomic, weak) NSMenuItem *matched;
@property(nonatomic) BOOL tracking;
@end

static bool topMenuIndicators=false;
static id indicatorMonitor;

static NSString *baseMenuTitle(NSMenu *menu) {
    return [[menu.title componentsSeparatedByString:@" (⌥"] firstObject];
}

void setMacMenuIndicators(bool visible) {
    topMenuIndicators=visible;
    for(NSMenuItem *item in NSApp.mainMenu.itemArray) {
        NSString *name=baseMenuTitle(item.submenu);
        if(![@[@"File",@"Edit",@"View",@"Workbench",@"Settings",@"Help"] containsObject:name])continue;
        if(!visible){item.attributedTitle=nil;continue;}
        NSMutableAttributedString *title=[[NSMutableAttributedString alloc] initWithString:item.title];
        NSRange range=[item.title rangeOfString:[name substringToIndex:1] options:NSCaseInsensitiveSearch];
        if(range.location!=NSNotFound)[title addAttribute:NSUnderlineStyleAttributeName value:@(NSUnderlineStyleSingle) range:range];
        item.attributedTitle=title;
    }
}

static void underlineMenuCommands(NSMenu *menu) {
    NSDictionary *commands=menuCommands[baseMenuTitle(menu)];
    for(NSMenuItem *item in menu.itemArray) {
        NSString *key=commands[item.title];if(!key)continue;
        NSString *display=item.title;
        NSRange range=[display rangeOfString:key options:NSCaseInsensitiveSearch];
        if(range.location==NSNotFound){display=[NSString stringWithFormat:@"%@ (%@)",display,key];range=[display rangeOfString:key options:NSBackwardsSearch];}
        NSMutableAttributedString *title=[[NSMutableAttributedString alloc] initWithString:display];
        [title addAttribute:NSUnderlineStyleAttributeName value:@(NSUnderlineStyleSingle) range:range];
        item.attributedTitle=title;
    }
}

@implementation WBMenuAccessDelegate
- (BOOL)respondsToSelector:(SEL)selector {
    return [super respondsToSelector:selector] || [self.original respondsToSelector:selector];
}
- (id)forwardingTargetForSelector:(SEL)selector { return self.original; }
- (void)menuWillOpen:(NSMenu *)menu {
    if([self.original respondsToSelector:_cmd])[self.original menuWillOpen:menu];
    self.tracking=YES;activeAccessMenu=menu;underlineMenuCommands(menu);
}
- (void)menuDidClose:(NSMenu *)menu {
    self.tracking=NO;
    if(activeAccessMenu==menu)activeAccessMenu=menu.supermenu;
    if([self.original respondsToSelector:_cmd])[self.original menuDidClose:menu];
}
- (BOOL)menuHasKeyEquivalent:(NSMenu *)menu forEvent:(NSEvent *)event target:(id *)target action:(SEL *)action {
    NSEventModifierFlags modifiers=event.modifierFlags & (NSEventModifierFlagCommand|NSEventModifierFlagControl|NSEventModifierFlagOption);
    // An open menu owns these letters even when an editor was focused before it opened.
    if(self.tracking && activeAccessMenu==menu && !modifiers && event.charactersIgnoringModifiers.length==1) {
        NSString *key=event.charactersIgnoringModifiers.uppercaseString;
        NSDictionary *commands=menuCommands[baseMenuTitle(menu)];
        for(NSMenuItem *item in menu.itemArray)if(item.enabled && !item.hidden && [commands[item.title] isEqualToString:key]) {
            self.matched=item;*target=self;*action=@selector(performMenuMnemonic:);return YES;
        }
    }
    if([self.original respondsToSelector:_cmd])return [self.original menuHasKeyEquivalent:menu forEvent:event target:target action:action];
    return NO;
}
- (void)performMenuMnemonic:(id)sender {
    (void)sender;NSMenuItem *item=self.matched;NSMenu *menu=item.menu;
    if(!item || !menu || !item.enabled)return;
    NSInteger index=[menu indexOfItem:item];
    if(!item.submenu)[menu cancelTracking];
    [menu performActionForItemAtIndex:index];
}
@end

static void installMenuAccess(NSMenu *menu) {
    if(!menu)return;
    if(menuCommands[baseMenuTitle(menu)] || objc_getAssociatedObject(menu.supermenu,&menuDelegateAssociation)) {
        WBMenuAccessDelegate *proxy=objc_getAssociatedObject(menu,&menuDelegateAssociation);
        if(!proxy){proxy=[WBMenuAccessDelegate new];objc_setAssociatedObject(menu,&menuDelegateAssociation,proxy,OBJC_ASSOCIATION_RETAIN_NONATOMIC);}
        if(menu.delegate!=proxy){proxy.original=menu.delegate;menu.delegate=proxy;}
        underlineMenuCommands(menu);
    }
    for(NSMenuItem *item in menu.itemArray)installMenuAccess(item.submenu);
}

bool macMenuAnchor(const char *name, int *x, int *y) {
    @autoreleasepool {
        NSString *title=[NSString stringWithUTF8String:name];
        auto readFrame=[&](id element) {
            if(![element respondsToSelector:@selector(accessibilityFrame)])return false;
            NSRect frame=[(id<NSAccessibility>)element accessibilityFrame];
            NSScreen *primary=NSScreen.screens.firstObject;
            if(!primary || NSIsEmptyRect(frame))return false;
            *x=(int)NSMinX(frame);*y=(int)(NSMaxY(primary.frame)-NSMinY(frame));
            return true;
        };
        // AppKit may vend a separate accessibility element for a menu-bar item.
        id bar=NSApp.accessibilityMenuBar;
        if([bar respondsToSelector:@selector(accessibilityChildren)])for(id element in [(id<NSAccessibility>)bar accessibilityChildren]) {
            NSString *label=[element respondsToSelector:@selector(accessibilityTitle)]?[(id<NSAccessibility>)element accessibilityTitle]:nil;
            if([label isEqualToString:title] && readFrame(element))return true;
        }
        for(NSMenuItem *item in NSApp.mainMenu.itemArray)
            if([baseMenuTitle(item.submenu) isEqualToString:title] && readFrame(item))return true;
        return false;
    }
}

void registerMacMenuCommand(const char *menu, const char *title, char key) {
    @autoreleasepool {
        if(!indicatorMonitor && NSApp)indicatorMonitor=[NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskFlagsChanged handler:^NSEvent *(NSEvent *event) {
            setMacMenuIndicators((event.modifierFlags&NSEventModifierFlagOption)!=0);return event;
        }];
        if(!menuCommands)menuCommands=[NSMutableDictionary dictionary];
        NSString *name=[NSString stringWithUTF8String:menu];
        if(!menuCommands[name])menuCommands[name]=[NSMutableDictionary dictionary];
        menuCommands[name][[NSString stringWithUTF8String:title]]=[NSString stringWithFormat:@"%c",key];
        installMenuAccess(NSApp.mainMenu);setMacMenuIndicators(topMenuIndicators);
    }
}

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
    static bool configured=false;
    if(configured)return;
    configured=true;
    @autoreleasepool {
        // A volatile, process-only override: never change user/system preferences.
        NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
        NSMutableDictionary *arguments = [[defaults volatileDomainForName:NSArgumentDomain] mutableCopy];
        if (!arguments) arguments = [NSMutableDictionary dictionary];
        arguments[@"NSDisabledDictationMenuItem"] = @YES;
        arguments[@"NSDisabledCharacterPaletteMenuItem"] = @YES;
        // Workbench provides its own state-synchronized Full Screen action.
        arguments[@"NSFullScreenMenuItemEverywhere"] = @NO;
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
                cleanMenu(root);installMenuAccess(root);
            });
        }];
        [center addObserverForName:NSMenuDidBeginTrackingNotification object:nil queue:nil
                       usingBlock:^(NSNotification *notification) {
            NSMenu *menu=notification.object;
            cleanMenu(menu,true);installMenuAccess(menu);
            WBMenuAccessDelegate *proxy=objc_getAssociatedObject(menu,&menuDelegateAssociation);
            proxy.tracking=YES;activeAccessMenu=menu;
        }];
        [center addObserverForName:NSMenuDidEndTrackingNotification object:nil queue:nil
                       usingBlock:^(NSNotification *notification) {
            WBMenuAccessDelegate *proxy=objc_getAssociatedObject(notification.object,&menuDelegateAssociation);
            proxy.tracking=NO;
            if(activeAccessMenu==notification.object)activeAccessMenu=((NSMenu *)notification.object).supermenu;
        }];
    }
}
