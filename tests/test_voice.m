// The test socket accepts only in-memory scripted events. No keys or network calls.
#import "../native/crimson_voice.m"

@interface VoiceFixture : NSObject <CrimsonVoiceTransport>
@property NSMutableArray<NSDictionary *> *events;
@property NSMutableArray<NSDictionary *> *sent;
@end
@implementation VoiceFixture
- (instancetype)init {
    if ((self = [super init])) {
        _sent = [NSMutableArray new];
        _events = [@[@{@"type":@"session.created"}, @{@"type":@"session.updated"}] mutableCopy];
    }
    return self;
}
- (void)receiveMessageWithCompletionHandler:(void (^)(NSURLSessionWebSocketMessage *, NSError *))completion {
    if (!self.events.count) { completion(nil,nil); return; }
    NSData *data = [NSJSONSerialization dataWithJSONObject:self.events.firstObject options:0 error:nil];
    [self.events removeObjectAtIndex:0];
    NSString *text = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
    completion([[NSURLSessionWebSocketMessage alloc] initWithString:text], nil);
}
- (void)sendMessage:(NSURLSessionWebSocketMessage *)message completionHandler:(void (^)(NSError *))completion {
    NSData *data = [message.string dataUsingEncoding:NSUTF8StringEncoding];
    [self.sent addObject:[NSJSONSerialization JSONObjectWithData:data options:0 error:nil]];
    completion(nil);
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        assert(argc == 2);
        NSString *path = [NSString stringWithUTF8String:argv[1]];
        NSDictionary *req = @{@"text":@"A test of “quoted” text.\nAnd a second line.",@"style":@"soft",@"voice":@"marin",@"path":path};
        NSDictionary *delta = @{@"type":@"response.output_audio.delta", @"delta":@"AQIDBA=="};
        NSDictionary *done = @{@"type":@"response.done",@"response":@{@"status":@"completed"}};
        for (NSArray *events in @[@[], @[done], @[delta, @{@"type":@"response.done",@"response":@{@"status":@"incomplete"}}],
                                  @[@{@"type":@"error", @"error":@{@"message":@"must not escape"}}],
                                  @[@{@"type":@"response.output_audio.delta", @"delta":@"==="},done]]) {
            VoiceFixture *f = [VoiceFixture new];
            [f.events addObjectsFromArray:events];
            NSString *error = readTake(f,req,DISPATCH_TIME_NOW);
            assert(error && ![error containsString:@"must not escape"]);
            assert(![NSFileManager.defaultManager fileExistsAtPath:path]);
        }
        VoiceFixture *f = [VoiceFixture new];
        [f.events addObjectsFromArray:@[delta,delta,done]];
        assert(readTake(f,req,DISPATCH_TIME_NOW) == nil);
        assert(f.sent.count == 3);
        assert([f.sent[0][@"session"][@"audio"][@"output"][@"voice"] isEqual:@"marin"]);
        assert([f.sent[1][@"item"][@"content"][0][@"text"] isEqual:req[@"text"]]);
        assert([f.sent[2][@"type"] isEqual:@"response.create"]);
        NSData *bytes = [NSData dataWithContentsOfFile:path];
        assert(bytes.length == 52);
        assert(memcmp(bytes.bytes, "RIFF", 4) == 0);
        assert(memcmp((const char *)bytes.bytes + 44, "\1\2\3\4\1\2\3\4", 8) == 0);
        puts("PASS Realtime request sequence, PCM assembly, failed and incomplete takes");
    }
}
