#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>

extern void *blood_mac_nswindow(uint64_t host);
extern uint64_t blood_ui_post_event(uint64_t host, uint64_t kind, uint64_t mods, int64_t a, int64_t b);

enum { LOOK_CHANGED = 0x5001, STATUS_CLICKED, MENU_PICKED };
enum { MENU_OPEN = 1, MENU_QUIT = 2 };

@interface SmallcastApplication : NSApplication
@end
@implementation SmallcastApplication
// Blood's ensure_app_initialized (pkg/ui mac/shell_mac.m:2207) asks for a Dock icon.
- (BOOL)setActivationPolicy:(__unused NSApplicationActivationPolicy)wanted {
    return [super setActivationPolicy:NSApplicationActivationPolicyAccessory];
}
@end

void sc_make_app(void) {
    static id<NSObject> awake;
    [SmallcastApplication sharedApplication];
    awake = [NSProcessInfo.processInfo beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep reason:@"Answer the shortcut at once"];
}

int32_t sc_is_light(void) {
    NSAppearanceName look = [NSApp.effectiveAppearance bestMatchFromAppearancesWithNames:@[ NSAppearanceNameAqua, NSAppearanceNameDarkAqua ]];
    return [look isEqualToString:NSAppearanceNameAqua];
}

@interface Watcher : NSObject <NSMenuItemValidation>
@property uint64_t host;
@property NSStatusItem *item;
@property NSMenu *menu;
@end
@implementation Watcher
- (void)observeValueForKeyPath:(__unused NSString *)path ofObject:(__unused id)object change:(__unused NSDictionary *)change context:(__unused void *)context {
    blood_ui_post_event(self.host, LOOK_CHANGED, 0, 0, 0);
}
- (void)clicked:(NSStatusBarButton *)button {
    if (NSApp.currentEvent.type != NSEventTypeRightMouseDown) {
        blood_ui_post_event(self.host, STATUS_CLICKED, 0, 0, 0);
        return;
    }
    self.item.menu = self.menu;
    [button performClick:nil];
    self.item.menu = nil;
}
- (void)picked:(NSMenuItem *)item {
    blood_ui_post_event(self.host, MENU_PICKED, 0, item.tag, 0);
}
- (void)showPreferences:(__unused id)sender {
}
- (BOOL)validateMenuItem:(NSMenuItem *)item {
    return item.action != @selector(showPreferences:);
}
@end

static Watcher *watcher;

void sc_prepare_panel(uint64_t host) {
    NSWindow *panel = (__bridge NSWindow *)blood_mac_nswindow(host);
    panel.animationBehavior = NSWindowAnimationBehaviorNone;
    panel.collectionBehavior |= NSWindowCollectionBehaviorIgnoresCycle;
    watcher = [Watcher new];
    watcher.host = host;
    [NSApp addObserver:watcher forKeyPath:@"effectiveAppearance" options:0 context:NULL];
}

static CAMetalLayer *surface(NSView *view) {
    if ([view.layer isKindOfClass:CAMetalLayer.class]) return (CAMetalLayer *)view.layer;
    for (NSView *child in view.subviews) {
        CAMetalLayer *found = surface(child);
        if (found) return found;
    }
    return nil;
}

static CAMetalLayer *panel_surface(uint64_t host) { return surface(((__bridge NSWindow *)blood_mac_nswindow(host)).contentView); }

// Only one: the panel's picture keeps a surface, so taking all three can block for a full second.
void sc_drop_spare_surfaces(uint64_t host) {
    @autoreleasepool {
        CAMetalLayer *layer = panel_surface(host);
        layer.drawableSize = CGSizeMake(1, 1);
        [layer nextDrawable];
    }
}

void sc_restore_surfaces(uint64_t host) {
    @autoreleasepool {
        CAMetalLayer *layer = panel_surface(host);
        CGFloat scale = layer.contentsScale;
        layer.drawableSize = CGSizeMake(round(layer.bounds.size.width * scale), round(layer.bounds.size.height * scale));
        [layer nextDrawable];
    }
}

static NSMenuItem *entry(NSString *title, SEL action, NSString *key, NSInteger tag) {
    NSMenuItem *item = [[NSMenuItem alloc] initWithTitle:title action:action keyEquivalent:key];
    item.target = watcher;
    item.tag = tag;
    return item;
}

void sc_add_status_item(void) {
    watcher.menu = [NSMenu new];
    [watcher.menu addItem:entry(@"Open", @selector(picked:), @"", MENU_OPEN)];
    [watcher.menu addItem:entry(@"Preferences…", @selector(showPreferences:), @",", 0)];
    [watcher.menu addItem:NSMenuItem.separatorItem];
    [watcher.menu addItem:entry(@"Quit", @selector(picked:), @"q", MENU_QUIT)];

    watcher.item = [NSStatusBar.systemStatusBar statusItemWithLength:NSSquareStatusItemLength];
    NSStatusBarButton *button = watcher.item.button;
    NSImage *image = [NSBundle.mainBundle imageForResource:@"tray"];
    image.size = NSMakeSize(18, 18);
    image.template = YES;
    button.image = image;
    button.accessibilityLabel = @"smallcast blood";
    button.target = watcher;
    button.action = @selector(clicked:);
    [button sendActionOn:NSEventMaskLeftMouseDown | NSEventMaskRightMouseDown];
}

void sc_open_app(const uint8_t *path, size_t length) {
    NSString *file = [[NSString alloc] initWithBytes:path length:length encoding:NSUTF8StringEncoding];
    [NSWorkspace.sharedWorkspace openApplicationAtURL:[NSURL fileURLWithPath:file]
                                        configuration:NSWorkspaceOpenConfiguration.configuration
                                    completionHandler:^(__unused NSRunningApplication *app, NSError *error) {
                                        if (error) NSLog(@"could not open %@: %@", file, error);
                                    }];
}
