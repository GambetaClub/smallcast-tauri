#import <AppKit/AppKit.h>
#import <Carbon/Carbon.h>

static NSWindow *panel(void) {
    for (NSWindow *window in NSApp.windows)
        if ([window isKindOfClass:NSPanel.class] && window.level == NSScreenSaverWindowLevel) return window;
    fprintf(stderr, "check: the app has no panel at the level of the screen saver\n");
    exit(1);
}

void ck_press(uint32_t code, uint32_t flags, uint32_t character) {
    unichar one = (unichar)character;
    NSString *text = [NSString stringWithCharacters:&one length:1];
    [NSApp postEvent:[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:flags timestamp:NSProcessInfo.processInfo.systemUptime
                                  windowNumber:panel().windowNumber context:nil characters:text charactersIgnoringModifiers:text isARepeat:NO keyCode:(unsigned short)code]
             atStart:NO];
}

void ck_shortcut(uint32_t number) {
    // The first window of a process gets this signature (pkg/ui mac/shell_mac.m:68).
    EventHotKeyID key = { .signature = 'BlUI', .id = number };
    EventRef event = NULL;
    CreateEvent(NULL, kEventClassKeyboard, kEventHotKeyPressed, GetCurrentEventTime(), kEventAttributeNone, &event);
    SetEventParameter(event, kEventParamDirectObject, typeEventHotKeyID, sizeof key, &key);
    SendEventToEventTarget(event, GetApplicationEventTarget());
    ReleaseEvent(event);
}

void ck_lose_focus(void) {
    [NSNotificationCenter.defaultCenter postNotificationName:NSWindowDidResignKeyNotification object:panel()];
}

int32_t ck_on_screen(void) { return panel().isVisible; }

int32_t ck_has_dock_icon(void) { return NSApp.activationPolicy != NSApplicationActivationPolicyAccessory; }

void ck_compose(const uint8_t *bytes, size_t length) {
    NSString *text = [[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding];
    [(id<NSTextInputClient>)panel().firstResponder setMarkedText:text selectedRange:NSMakeRange(text.length, 0) replacementRange:NSMakeRange(NSNotFound, 0)];
}

void ck_commit(const uint8_t *bytes, size_t length) {
    NSString *text = [[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding];
    [(id<NSTextInputClient>)panel().firstResponder insertText:text replacementRange:NSMakeRange(NSNotFound, 0)];
}

uint64_t ck_cpu_ns(void) { return clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID); }
