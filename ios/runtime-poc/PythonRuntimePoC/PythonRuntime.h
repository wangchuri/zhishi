#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// 独立 Python 运行时模块：只负责解释器初始化、后端启动和日志。
/// 业务逻辑不在 Swift/ObjC 中重写，全部由 app/ 下的 Python 代码承担。
@interface PythonRuntime : NSObject

+ (instancetype)shared;

/// 在独立工作线程初始化 CPython，并导入 app/server.py 的 start_in_thread()。
/// 多次调用只初始化一次。
- (void)startWithResourcePath:(NSString *)resourcePath
                       dataDir:(NSString *)dataDir
                          port:(NSInteger)port
                    logHandler:(void (^ _Nullable)(NSString *line))logHandler;

@property (nonatomic, readonly, getter=isStarted) BOOL started;

@end

NS_ASSUME_NONNULL_END
