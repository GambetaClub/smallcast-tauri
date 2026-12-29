#import "native.h"
#import <ServiceManagement/ServiceManagement.h>

int64_t sc_login_status(void) { return SMAppService.mainAppService.status; }

int64_t sc_set_login(int32_t on, uint8_t *why, size_t room) {
    @autoreleasepool {
        NSError *error;
        SMAppService *app = SMAppService.mainAppService;
        if (on ? [app registerAndReturnError:&error] : [app unregisterAndReturnError:&error]) return -1;
        NSUInteger used = 0;
        NSString *said = error.localizedDescription;
        [said getBytes:why maxLength:room usedLength:&used encoding:NSUTF8StringEncoding options:0 range:NSMakeRange(0, said.length) remainingRange:NULL];
        return (int64_t)used;
    }
}

int32_t sc_starts_old_way(const uint8_t *agent, size_t length) {
    @autoreleasepool {
        NSDictionary *job = [NSDictionary dictionaryWithContentsOfURL:[NSURL fileURLWithPath:sc_string(agent, length)] error:NULL];
        id arguments = job[@"ProgramArguments"];
        id program = job[@"Program"] ?: ([arguments isKindOfClass:NSArray.class] ? [arguments firstObject] : nil);
        return [job[@"Label"] isEqual:@"smallcast"] && [program isKindOfClass:NSString.class] && [program hasPrefix:@"/Applications/smallcast.app/"];
    }
}
