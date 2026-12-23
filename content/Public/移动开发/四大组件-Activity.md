# 前言

Android 是一种基于 Linux 是自由及[开放源代码](https://zhida.zhihu.com/search?content_id=227738927&content_type=Article&match_order=1&q=%E5%BC%80%E6%94%BE%E6%BA%90%E4%BB%A3%E7%A0%81&zd_token=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJ6aGlkYV9zZXJ2ZXIiLCJleHAiOjE3OTc3NTYxMDgsInEiOiLlvIDmlL7mupDku6PnoIEiLCJ6aGlkYV9zb3VyY2UiOiJlbnRpdHkiLCJjb250ZW50X2lkIjoyMjc3Mzg5MjcsImNvbnRlbnRfdHlwZSI6IkFydGljbGUiLCJtYXRjaF9vcmRlciI6MSwiemRfdG9rZW4iOm51bGx9.o9SBhzWSrnzUoY77xSq-O0iDvr2REli2ILbcF2jyW80&zhida_source=entity)的操作系统，Android分为四个层，从高层到底层分别是应用程序层、应用程序框架层、系统[运行库](https://zhida.zhihu.com/search?content_id=227738927&content_type=Article&match_order=1&q=%E8%BF%90%E8%A1%8C%E5%BA%93&zd_token=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJ6aGlkYV9zZXJ2ZXIiLCJleHAiOjE3OTc3NTYxMDgsInEiOiLov5DooYzlupMiLCJ6aGlkYV9zb3VyY2UiOiJlbnRpdHkiLCJjb250ZW50X2lkIjoyMjc3Mzg5MjcsImNvbnRlbnRfdHlwZSI6IkFydGljbGUiLCJtYXRjaF9vcmRlciI6MSwiemRfdG9rZW4iOm51bGx9.H2RRUnkG7zT5jSELmgPGUfbHQv2MR6KASiqRlZ0qWKI&zhida_source=entity)层和 Linux 内核层

而 Android 有四大基本组件：
1. [Activity](https://link.zhihu.com/?target=https%3A//baike.baidu.com/item/Activity/7304419%3FfromModule%3Dlemma_inlink)
2. [Service](https://link.zhihu.com/?target=https%3A//baike.baidu.com/item/Service/20122848%3FfromModule%3Dlemma_inlink) 服务
3. BroadcastReceiver 广播接收器
4. [Content Provider](https://link.zhihu.com/?target=https%3A//baike.baidu.com/item/Content%2520Provider/628987%3FfromModule%3Dlemma_inlink) 内容提供者

得益于 ai 工具的发展，我们目前能够很方便的构建简单的工程来了解一些比较基础的组件。处于移动安全研究以及熟悉移动端开发的目的，我们构建一个包含各类组件的建议 APP 程序，用于加固和一些安全原理的测试。

本次开发使用到的工具：
1. Android Studio 
2. Android SDK 的 API 37 平台 和 Android NDK 28.2.13676358
3. 小米 MI6 MIUI 10 9.5.30
4. android 安全补丁版本 2019-05-01

# 简单介绍

Activity 是一个应用程序组件，提供一个屏幕，用户可以用来交互为了完成某项任务。据我目前的个人理解，是对我们面对的屏幕的一种抽象方式。Activity 中所有操作都与用户密切相关，是一个负责与**用户交互**的组件，可以通过 setContentView(View) 来显示指定控件

在一个 android 应用中，一个 Activity 通常就是一个单独的屏幕，它上面可以显示一些控件也可以监听并处理用户的事件做出响应。Activity 之间可以通过 Intent 进行通信。

如果对操作系统了解，那就能知道操作系统的进程管理方式中，各种进程存在各种状态。类比进程的状态，Activity 也存在几种基本状态：

- 活动状态（Resumed）：当一个新的 Activity 启动并进入任务返回栈时，通常会成为栈顶 Activity。系统调用 onResume() 后，它处于前台，用户可以与它交互。
- 暂停状态（Paused）：如果一个非全屏或透明的 Activity 出现在它上方，原 Activity 可能失去焦点并收到 onPause()。它仍可能部分可见，窗口仍与窗口管理器关联，实例及成员变量也仍保留在内存中。
- 停止状态（Stopped）：如果 Activity 完全被覆盖，变得不可见，系统会调用 onStop()。此时它的窗口已隐藏，只要进程还在，Activity 实例和成员变量通常仍保留。重新可见时，系统会调用 onRestart()，随后调用 onStart()。

系统需要回收内存时，可能终止承载 Activity 的进程，处于停止状态的 Activity 更容易受到影响。用户再次返回页面时，系统会通过 onCreate() 重新创建 Activity，并传入先前保存的状态（如果有）。原实例的成员变量会随进程结束而丢失，需要从 savedInstanceState 或持久化数据中恢复。

![[Pasted image 20261222163743.png|460]]

Activity 也大致遵循这样的生命周期，一次性列举出来有助于我们辅助理解具体相关的原理。

1. onCreate()：在 Activity 创建时调用，通常做一些初始化设置，不可见，只在 Activity 创建时执行一次
2. onStart()：在 Activity 即将可见时调用，可见，在 Activity 中多次调用，不在前台，不可交互，初始化工作
3. onResume()：在 Activity 获取焦点开始与用户交互时调用，在前台，开启动画和[独占设备](https://zhida.zhihu.com/search?content_id=227738927&content_type=Article&match_order=1&q=%E7%8B%AC%E5%8D%A0%E8%AE%BE%E5%A4%87&zd_token=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJ6aGlkYV9zZXJ2ZXIiLCJleHAiOjE3OTc3NTYxMDgsInEiOiLni6zljaDorr7lpIciLCJ6aGlkYV9zb3VyY2UiOiJlbnRpdHkiLCJjb250ZW50X2lkIjoyMjc3Mzg5MjcsImNvbnRlbnRfdHlwZSI6IkFydGljbGUiLCJtYXRjaF9vcmRlciI6MSwiemRfdG9rZW4iOm51bGx9.Gm_5X8w1hvF80EoTrFd-RPkpHzKlW39lsony5IgCIGc&zhida_source=entity)
4. onPause()：在当前 Activity 被其它 Activity 覆盖或锁屏时调用，可见，程序状态的保存，独占设备和动画的关闭，以及一些数据的保存最好在 onPause 中进行，但不能太耗时
5. onStop()：在 Activity 对用户不可见时调用，不可见，其对象还在内存中，系统内存不足时可能不会执行 onStop()方法
6. onDestroy()：在 Activity 销毁时调用
7. onRestart()：在 Activity 从停止状态再次启动时调用

# 工程实现

下面来看看项目中 MainActivity 初始化的 onCreate 函数是如何编写的。
- super.onCreate 执行了父类的初始化逻辑
- enableEdgeToEdge 则允许界面延伸到状态栏和导航栏区域

```kotlin
super.onCreate(savedInstanceState)  
enableEdgeToEdge()
```

初始化完毕后就可以着手搭建 compose 界面了。顺带介绍一下：Jetpack Compose 是 Android 的一套 UI 工具，用 Kotlin 函数描述界面。 传统的 XML 界面通常指 Android 的 View 系统：用 XML 定义布局，再用 Kotlin 或 Java 设置内容、处理点击。

这里 CounterScreen() 就是计数器页面内容的描述，它用 Kotlin 声明页面里有哪些控件、怎么排列、显示什么，以及点击后调用什么。

```kotlin
setContent {  
    TestAppHelloWorldTheme {  
        Scaffold(modifier = Modifier.fillMaxSize()) { innerPadding ->  
            CounterScreen(  
                counter = counter,  
                serviceReady = counterService != null,  
                receivedBroadcast = receivedBroadcast,  
                onIncrement = { counterService?.increment() },  
                onRead = { counter = CounterProvider.read(this) },  
                modifier = Modifier.padding(innerPadding)  
            )  
        }  
    }}
}

@Composable  
private fun CounterScreen(  
    counter: Int,  
    serviceReady: Boolean,  
    receivedBroadcast: Boolean,  
    onIncrement: () -> Unit,  
    onRead: () -> Unit,  
    modifier: Modifier = Modifier  
) { ... }
```

onStart() 和 onStop() 是 Android 自动调用的一对 Activity 生命周期回调。我的项目在页面变得可见时连接 Service、注册广播接收器，在页面不可见时解除这些连接。这也很容易理解，本质就是资源的注册与资源的释放，这在很多工程中都存在共通性。具体的服务和广播留到后面再解释。这里先简单看一下相关入口代码。

```kotlin
override fun onStart() {  
    super.onStart()  
    ContextCompat.registerReceiver(  
        this,  
        counterChangedReceiver,  
        IntentFilter(CounterChangedReceiver.action(this)),  
        ContextCompat.RECEIVER_NOT_EXPORTED  
    )  
    counter = CounterProvider.read(this)  
    bindService(Intent(this, CounterService::class.java), serviceConnection, BIND_AUTO_CREATE)  
}  
  
override fun onStop() {  
    unbindService(serviceConnection)  
    counterService = null  
    unregisterReceiver(counterChangedReceiver)  
    super.onStop()  
}
```

# 完整代码

给出完整的 MainActivity 代码的实现。

```kotlin
class MainActivity : ComponentActivity() {  
    private var counter by mutableStateOf(0)  
    private var receivedBroadcast by mutableStateOf(false)  
    private var counterService by mutableStateOf<CounterService.CounterBinder?>(null)  
    private val counterChangedReceiver = CounterChangedReceiver {  
        counter = CounterProvider.read(this)  
        receivedBroadcast = true  
    }  
    private val serviceConnection = object : ServiceConnection {  
        override fun onServiceConnected(name: ComponentName, service: IBinder) {  
            counterService = service as CounterService.CounterBinder  
        }  
  
        override fun onServiceDisconnected(name: ComponentName) {  
            counterService = null  
        }  
    }  
  
    override fun onCreate(savedInstanceState: Bundle?) {  
        super.onCreate(savedInstanceState)  
        enableEdgeToEdge()  
        setContent {  
            TestAppHelloWorldTheme {  
                Scaffold(modifier = Modifier.fillMaxSize()) { innerPadding ->  
                    CounterScreen(  
                        counter = counter,  
                        serviceReady = counterService != null,  
                        receivedBroadcast = receivedBroadcast,  
                        onIncrement = { counterService?.increment() },  
                        onRead = { counter = CounterProvider.read(this) },  
                        modifier = Modifier.padding(innerPadding)  
                    )  
                }  
            }        }    }  
  
    override fun onStart() {  
        super.onStart()  
        ContextCompat.registerReceiver(  
            this,  
            counterChangedReceiver,  
            IntentFilter(CounterChangedReceiver.action(this)),  
            ContextCompat.RECEIVER_NOT_EXPORTED  
        )  
        counter = CounterProvider.read(this)  
        bindService(Intent(this, CounterService::class.java), serviceConnection, BIND_AUTO_CREATE)  
    }  
  
    override fun onStop() {  
        unbindService(serviceConnection)  
        counterService = null  
        unregisterReceiver(counterChangedReceiver)  
        super.onStop()  
    }  
}  
  
@Composable  
private fun CounterScreen(  
    counter: Int,  
    serviceReady: Boolean,  
    receivedBroadcast: Boolean,  
    onIncrement: () -> Unit,  
    onRead: () -> Unit,  
    modifier: Modifier = Modifier  
) {  
    Column(  
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(24.dp),  
        verticalArrangement = Arrangement.spacedBy(12.dp)  
    ) {  
        Text(stringResource(R.string.demo_title), style = MaterialTheme.typography.headlineSmall)  
        Text(stringResource(R.string.counter_value, counter))  
        Button(onClick = onIncrement, enabled = serviceReady) {  
            Text(stringResource(R.string.increment_counter))  
        }  
        Button(onClick = onRead) {  
            Text(stringResource(R.string.read_counter))  
        }  
        val serviceStatus = if (serviceReady) R.string.service_ready else R.string.service_pending  
        val broadcastStatus = if (receivedBroadcast) R.string.broadcast_received else R.string.broadcast_pending  
        Text(stringResource(serviceStatus))  
        Text(stringResource(broadcastStatus))  
    }  
}  
  
@Preview(showBackground = true)  
@Composable  
private fun CounterPreview() {  
    TestAppHelloWorldTheme {  
        CounterScreen(1, serviceReady = true, receivedBroadcast = true, onIncrement = {}, onRead = {})  
    }  
}
```

参考链接：
1. [Android基础知识——四大组件 - 知乎](https://zhuanlan.zhihu.com/p/628232942)
