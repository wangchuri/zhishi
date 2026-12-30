#import "PythonRuntime.h"

#import <Python/Python.h>
#import <os/log.h>
#import <unistd.h>

@interface PythonRuntime ()
@property (nonatomic, readwrite, getter=isStarted) BOOL started;
@property (nonatomic, strong) NSThread *pythonThread;
@property (nonatomic, strong, nullable) NSPipe *logPipe;
@property (nonatomic, copy, nullable) void (^logHandler)(NSString *line);
@property (nonatomic, copy, nullable) NSString *logFilePath;
@end

@implementation PythonRuntime

+ (instancetype)shared {
    static PythonRuntime *instance;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        instance = [[self alloc] init];
    });
    return instance;
}

- (void)appendLog:(NSString *)line {
    if (line.length == 0) return;
    os_log_t logger = os_log_create("com.zhishi.runtimepoc", "python");
    // 注意：这里绝不能再 NSLog/写 stderr——Python 的 stderr 已被 dup2 到
    // 本模块的管道；再写 stderr 会形成 日志→管道→日志 的递归回环。
    os_log_info(logger, "%{public}@", line);
    @synchronized (self) {
        if (self.logFilePath.length > 0) {
            NSFileManager *fm = [NSFileManager defaultManager];
            if (![fm fileExistsAtPath:self.logFilePath]) {
                [fm createFileAtPath:self.logFilePath contents:nil attributes:nil];
            }
            NSFileHandle *handle = [NSFileHandle fileHandleForWritingAtPath:self.logFilePath];
            if (handle != nil) {
                @try {
                    [handle seekToEndOfFile];
                    NSData *data = [[line stringByAppendingString:@"\n"] dataUsingEncoding:NSUTF8StringEncoding];
                    [handle writeData:data];
                } @catch (NSException *exception) {
                } @finally {
                    [handle closeFile];
                }
            }
        }
    }
    if (self.logHandler) {
        self.logHandler(line);
    }
}

- (void)installStdioPipe {
    NSPipe *pipe = [NSPipe pipe];
    self.logPipe = pipe;
    // Python 的 print() / logging 走 fd 1/2；重定向到管道后接到原生日志。
    dup2(pipe.fileHandleForWriting.fileDescriptor, STDOUT_FILENO);
    dup2(pipe.fileHandleForWriting.fileDescriptor, STDERR_FILENO);
    __weak typeof(self) weakSelf = self;
    pipe.fileHandleForReading.readabilityHandler = ^(NSFileHandle *handle) {
        NSData *data = handle.availableData;
        if (data.length == 0) return;
        NSString *text = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        if (text.length == 0) return;
        for (NSString *line in [text componentsSeparatedByCharactersInSet:[NSCharacterSet newlineCharacterSet]]) {
            if (line.length > 0) [weakSelf appendLog:line];
        }
    };
}

- (void)startWithResourcePath:(NSString *)resourcePath
                       dataDir:(NSString *)dataDir
                          port:(NSInteger)port
                    logHandler:(void (^ _Nullable)(NSString *line))logHandler {
    @synchronized (self) {
        if (self.started) return;
        self.started = YES;
        self.logHandler = logHandler;
        self.logFilePath = [dataDir stringByAppendingPathComponent:@"runtime.log"];
    }
    [self appendLog:[NSString stringWithFormat:@"PythonRuntime start resource=%@ data=%@ port=%ld", resourcePath, dataDir, (long)port]];
    [self installStdioPipe];
    self.pythonThread = [[NSThread alloc] initWithTarget:self
                                                 selector:@selector(runPython:)
                                                   object:@{
                                                       @"resourcePath": resourcePath ?: @"",
                                                       @"dataDir": dataDir ?: @"",
                                                       @"port": @(port),
                                                   }];
    self.pythonThread.name = @"zhishi-python-runtime";
    self.pythonThread.qualityOfService = NSQualityOfServiceUserInitiated;
    [self.pythonThread start];
}

- (void)runPython:(NSDictionary *)args {
    @autoreleasepool {
        double _t0 = [NSDate timeIntervalSinceReferenceDate];
        NSString *resourcePath = args[@"resourcePath"] ?: @"";
        NSString *dataDir = args[@"dataDir"] ?: @"";
        NSInteger port = [args[@"port"] integerValue] ?: 17777;
        NSString *pythonHome = [resourcePath stringByAppendingPathComponent:@"python"];
        const char *appDirEnv = getenv("ZHISHI_IOS_APP_DIR");
        NSString *appDir = appDirEnv ? [NSString stringWithUTF8String:appDirEnv] : @"app";
        if (appDir.length == 0) appDir = @"app";
        NSString *appPath = [resourcePath stringByAppendingPathComponent:appDir];
        const char *moduleEnv = getenv("ZHISHI_IOS_APP_MODULE");
        NSString *moduleName = moduleEnv ? [NSString stringWithUTF8String:moduleEnv] : @"server";
        if (moduleName.length == 0) moduleName = @"server";
        [self appendLog:[NSString stringWithFormat:@"pythonHome=%@ appPath=%@ module=%@", pythonHome, appPath, moduleName]];

        setenv("ZHISHI_IOS", "1", 1);
        setenv("ZHISHI_IOS_DATA", dataDir.fileSystemRepresentation, 1);
        setenv("ZHISHI_IOS_PORT", [@(port) stringValue].UTF8String, 1);
        setenv("PYTHONUNBUFFERED", "1", 1);
        setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
        setenv("NO_COLOR", "1", 1);

        PyPreConfig preconfig;
        PyPreConfig_InitPythonConfig(&preconfig);
        preconfig.utf8_mode = 1;

        PyConfig config;
        PyConfig_InitPythonConfig(&config);
        config.buffered_stdio = 0;
        config.write_bytecode = 0;
        // 后端跑在独立工作线程，不抢主线程的信号处理器。
        config.install_signal_handlers = 0;
        config.parse_argv = 0;

        PyStatus status = Py_PreInitialize(&preconfig);
        if (PyStatus_Exception(status)) {
            [self appendLog:[NSString stringWithFormat:@"Python pre-init failed: %s", status.err_msg ?: "unknown"]];
            PyConfig_Clear(&config);
            return;
        }

        wchar_t *wHome = Py_DecodeLocale(pythonHome.fileSystemRepresentation, NULL);
        if (wHome == NULL) {
            [self appendLog:@"Python home path decode failed"];
            PyConfig_Clear(&config);
            return;
        }
        status = PyConfig_SetString(&config, &config.home, wHome);
        PyMem_RawFree(wHome);
        if (PyStatus_Exception(status)) {
            [self appendLog:[NSString stringWithFormat:@"Python home setup failed: %s", status.err_msg ?: "unknown"]];
            PyConfig_Clear(&config);
            return;
        }

        status = PyConfig_Read(&config);
        if (PyStatus_Exception(status)) {
            [self appendLog:[NSString stringWithFormat:@"Python config read failed: %s", status.err_msg ?: "unknown"]];
            PyConfig_Clear(&config);
            return;
        }

        wchar_t *wApp = Py_DecodeLocale(appPath.fileSystemRepresentation, NULL);
        if (wApp == NULL) {
            [self appendLog:@"Python app path decode failed"];
            PyConfig_Clear(&config);
            return;
        }
        status = PyWideStringList_Insert(&config.module_search_paths, 0, wApp);
        PyMem_RawFree(wApp);
        if (PyStatus_Exception(status)) {
            [self appendLog:[NSString stringWithFormat:@"Python module path setup failed: %s", status.err_msg ?: "unknown"]];
            PyConfig_Clear(&config);
            return;
        }

        char *argv[] = {"PythonRuntimePoC"};
        status = PyConfig_SetBytesArgv(&config, 1, argv);
        if (PyStatus_Exception(status)) {
            [self appendLog:[NSString stringWithFormat:@"Python argv setup failed: %s", status.err_msg ?: "unknown"]];
            PyConfig_Clear(&config);
            return;
        }

        status = Py_InitializeFromConfig(&config);
        PyConfig_Clear(&config);
        if (PyStatus_Exception(status)) {
            [self appendLog:[NSString stringWithFormat:@"Python init failed: %s", status.err_msg ?: "unknown"]];
            return;
        }

        [self appendLog:[NSString stringWithFormat:@"Python initialized: %s (+%.0f ms)", Py_GetVersion(), ([NSDate timeIntervalSinceReferenceDate] - _t0) * 1000.0]];
        // PyConfig.module_search_paths 在 iOS 上实测没有带进 sys.path；
        // 初始化后显式插入 app 目录，保证 server.py 可导入。
        PyObject *sysPathList = PySys_GetObject("path");
        PyObject *appPathObj = PyUnicode_FromString(appPath.fileSystemRepresentation);
        if (sysPathList != NULL && appPathObj != NULL) {
            PyList_Insert(sysPathList, 0, appPathObj);
        }
        Py_XDECREF(appPathObj);
        [self appendLog:[NSString stringWithFormat:@"%@.py exists=%d appPath=%@", moduleName, [[NSFileManager defaultManager] fileExistsAtPath:[appPath stringByAppendingPathComponent:[moduleName stringByAppendingPathExtension:@"py"]]] ? 1 : 0, appPath]];
        PyObject *sysPath = PySys_GetObject("path");
        if (sysPath != NULL) {
            PyObject *sysPathRepr = PyObject_Repr(sysPath);
            if (sysPathRepr != NULL) {
                const char *pathUtf8 = PyUnicode_AsUTF8(sysPathRepr);
                if (pathUtf8 != NULL) {
                    [self appendLog:[NSString stringWithFormat:@"sys.path=%@", [NSString stringWithUTF8String:pathUtf8] ?: @"(invalid)"]];
                }
                Py_DECREF(sysPathRepr);
            }
        }

        [self appendLog:[NSString stringWithFormat:@"Importing %@ (+%.0f ms)", moduleName, ([NSDate timeIntervalSinceReferenceDate] - _t0) * 1000.0]];
        PyObject *server = PyImport_ImportModule(moduleName.UTF8String);
        if (server == NULL) {
            PyObject *excType = NULL;
            PyObject *excValue = NULL;
            PyObject *excTraceback = NULL;
            PyErr_Fetch(&excType, &excValue, &excTraceback);
            PyErr_NormalizeException(&excType, &excValue, &excTraceback);
            if (excValue != NULL) {
                PyObject *excStr = PyObject_Str(excValue);
                if (excStr != NULL) {
                    const char *excUtf8 = PyUnicode_AsUTF8(excStr);
                    if (excUtf8 != NULL) {
                        [self appendLog:[NSString stringWithFormat:@"Import exception: %@", [NSString stringWithUTF8String:excUtf8] ?: @"(invalid)"]];
                    }
                    Py_DECREF(excStr);
                }
            }
            Py_XDECREF(excType);
            Py_XDECREF(excValue);
            Py_XDECREF(excTraceback);
            PyErr_Print();
            [self appendLog:[NSString stringWithFormat:@"Import %@.py failed", moduleName]];
            PyEval_SaveThread();
            return;
        }
        PyObject *result = PyObject_CallMethod(server, "start_in_thread", NULL);
        if (result == NULL) {
            PyErr_Print();
            [self appendLog:@"server.start_in_thread() failed"];
        } else {
            PyObject *repr = PyObject_Repr(result);
            if (repr != NULL) {
                const char *utf8 = PyUnicode_AsUTF8(repr);
                if (utf8 != NULL) {
                    [self appendLog:[NSString stringWithFormat:@"server.start_in_thread() -> %s", utf8]];
                }
                Py_DECREF(repr);
            }
            Py_DECREF(result);
        }
        Py_DECREF(server);
        [self appendLog:[NSString stringWithFormat:@"start_in_thread returned (+%.0f ms)", ([NSDate timeIntervalSinceReferenceDate] - _t0) * 1000.0]];

        // 释放 GIL，让 Python 里的 HTTP 服务线程继续执行。
        // 该 NSThread 保持存活直到进程退出；iOS 上不主动 finalize 解释器。
        PyEval_SaveThread();
        while (YES) {
            [NSThread sleepForTimeInterval:1.0];
        }
    }
}

@end
