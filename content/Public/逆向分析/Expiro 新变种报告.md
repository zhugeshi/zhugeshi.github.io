该被感染文件为 x64 版 VMware Tools rpctool.exe，版本为 12.3.5.46049。

样本采用控制流花指令、分散代码布局、随机寄存器选择、字符串加密及多层载荷保护等方式干扰静态分析。感染代码被安置在宿主 .text 原有的 CC 填充区域，通过跳转连接；同时，样本修改启动代码中的调用目标，将执行流引入感染代码，并改造、扩展原末节以容纳载荷。

原文件，190,912 字节：

```
92f1ff9b1c0dae8537755bf7ccce03e1444a504ca96919b0c2d9d5f3af0137b2
```

被感染文件，955,392 字节：

```
cc8e31edeada892ba41408238c8d8e178b9cd879b9049af701f660938fbc5726
```

样本原报告来自 https://www.52pojie.cn/thread-2136540-1-1.html 火绒安全分析报告。出于学习目的，这里我完成我个人的分析报告和一些原报告中未提到的逻辑的补充。由于时间原因，一些部分我简要略过或者未分析，如果有师傅希望进一步研究，可以联系我提供 ida 分析数据库，过程中使用了大模型去除混淆和恢复结构体，可能存在纰漏。

在省略过样本的提取和解密后，下面是去除混淆后的样本主体逻辑。

# 样本整体感染逻辑

在地区规避筛选之后，正式进入到感染阶段，病毒开发者设计了接力的形式来运行感染逻辑。

1. 判断是否是管理员权限，不是则退出
2. 枚举服务程序进行判断和感染
3. 全盘感染
4. 前两个感染路径最后会进入统一的回调函数处理

![image.png|600](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261120194225.png)

# 系统服务感染分支

常见的 RID 对应的权限级别:

| 完整性 RID | 级别    | 常见运行环境                 |
| ------- | ----- | ---------------------- |
| 0x2000  | 中完整性  | 普通启动的程序，包括管理员账户下未提升的程序 |
| 0x3000  | 高完整性  | 已通过 UAC 提升的管理员进程       |
| 0x4000  | 系统完整性 | 常见的 SYSTEM 系统进程        |
样本会对进程启动令牌的权限进行检查，如果进程 RID >= 0x3000 即通过 UAC 提升的管理员进程，则会启动服务进程感染逻辑。

枚举服务后，样本按照排除表排除一些重要的系统服务，防止被监控。包括（windefend/ `UI0Detect` / `svchost` / `TrustedInstaller` / `DllHost` 由解密函数从内存中解密出来。）

![image.png|621](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261119195729.png)

后续继续进行筛选，大致筛选逻辑可以总结如下:

1. 名称前两个字符为wd，跳过
2. 名称含windefend的，跳过
3. 名称或者路径含`UI0Detect` /`svchost` /`TrustedInstaller` /`DllHost`跳过
4. 在.\LocalService账户下的跳过
5. 路径长度 > 129的跳过

之后进入感染函数，如果成功则尝试修改服务权限。如果此服务已经自启动，则保持。否则尝试设置为自启动。

![image.png|624](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261119200229.png)

# 全盘感染分支

**全盘感染**全盘感染与服务程序感染也有相似的规避逻辑。

1. 浏览器规避（chrome.exe、msedge.exe）
2. 目录排除（\Winodws \ProgramData \Application Data \Microsoft）
3. 如果是移动硬盘会沉睡 100 秒再进行感染。

在经过筛选后，和上面的服务一样会进入感染的入口。

![image.png|804](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261120195128.png)

# 感染逻辑

`__int64 __fastcall main_injection_entry(const wchar_t *path, __int64 find_data, __int64 *context, __int64 context_size)` 主要感染函数声明，需要传入四个参数

1. path 目标文件宽字符路径
2. &FindFileData 目标文件属性，文件名，大小等相关信息
3. context 先前函数构造的上下文对象，提供载荷和各种处理对象
4. context_size 用于校验

 ![image.png|644](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261120203734.png)

可以看到样本在判断不同的文件类型后会执行不同的感染逻辑，下面主要分析 exe/scr 方向的感染逻辑。

## EXE/SCR 文件感染流程

样本首先会获取目标文件的一些信息，读取文件头，验证 PE 格式，仅接受 x86 或 AMD64 格式的目标文件。

![image.png|722](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261120204929.png)

之后可以恢复虚表函数来分析感染主流程。样本主要分两条支线来进行，一个是 payload 支线，一个是 process 感染支线。分别处理载荷和感染逻辑。

可以看到，在进行初始化后，样本启动 process 函数，传入时间和创建的 payload 对象进行感染逻辑。完成后计数器增加一，更新 payload 状态后重新加密保存配置。

初始化函数内部主要是对一些成员变量进行配置，并从内存中解密出配置。

![image.png|381](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261120205732.png)

之后调用 process 处理，传入的参数如下：

1. pe_processor: pe 处理对象
2. FileW1: 文件句柄对象
3. context->payload: 载荷地址
4. machine_type: 机器类型
5. payload_state: payload 配置
6. context->marker_state: 感染标记，可以判断是否被感染，支持写入/生成新的载荷

![image.png|761](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261120214857.png)

这里之后的代码就是主要的分析感染逻辑了，可以看出编写者的代码功底很强，功能也是错综复杂。这里我尽量分析作者使用的手法，用于学习。

### analyze_pe_layout

这个函数用于收集目标 pe 的一些信息收集，分为三种模式：

模式一，操作码为 0，用于收集候选区域和跳转点：

1. 记录节区中 0xCC 的地址和长度，样本主要记录长度大于等于 8 字节的空片段
2. 记录代码中间接跳转桩的地址和调用次数，要求：长度为 6、以 FF 25 开头的指令

其中第二条会扫描节内指令。在扫描到 `jmp qword ptr [rip + 位移] ` 的时候会计算跳转使用的间接地址，即 rip+位移。然后查找该位置是否是某个导入函数的地址，如果匹配，则将 `jmp qword ptr [rip + 位移] ` 的地址加入候选链表。本质是想通过 hook 导入函数的方式来劫持流程。

模式二，操作码为 1，统计直接调用候选位置的次数：

通过模式一记录的关键跳转的地址现在已经被记录，样本接下来做的是记录直接调用这个跳转指令的指令的次数。比如模式一记录的地址为 0x1080，只要节区代码中有类似 call 0x1080 的指令，计数器就会增加一。

模式三，操作码为 3：

同理，这里是统计间接调用记录地址的逻辑。

样本先用 0 收集信息，再用 1 记录

![image.png|475](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261122000635.png)
### alloc_mark_space

这个函数用于分配样本感染标记空间，主要有三个操作：

1. 修改最后一个节的节头，修改对应的 SizeOfRawData、VirtualSize
2. 修改 PE 可选头，修改 SizeOfImage
3. 给最后一节的文件中添加零字节，请求 160 字节，再从中选出一个 16 字节对齐的、长度为 128 字节的标记区域

这个地址空间后续用来写入 write_infection_marker 函数内部生成的 128 字节标记
### alloc_virus_space

这个函数通过定位最后一个节，继续申请分配空间，留给后续恶意载荷的嵌入。

```txt
最初：[最后一节原有内容]

第一次扩展后：[最后一节原有内容][标记预留区及对齐余量]

第二次扩展后：[最后一节原有内容][标记预留区及对齐余量][载荷承载区及对齐余量]
```

大小的计算方式为 SizeOfRawData+载荷请求长度 按照 FileAlignment 对齐
### build_embedded_code

![image.png|476](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261122144928.png)

里面主要是 init_maker 和 run_maker 函数

init_maker 主要做一些初始化的操作，他会根据系统时间和内存中保存的一张表生成随机种子。

![image.png|686](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261122145032.png)

之后将参数传入 D070 函数，此函数会根据 seed 和目标架构表示生成一串随机序列，规则如下：

1. 等于 0x8664（AMD64）：从 0～15 中选择，可以使用 R8～R15
2. 不等于 0x8664：从 0～7 中选择，仅使用基础寄存器编号

其中选择的范围是寄存器编号

|  编号 | x86 32 位寄存器 | x64 64 位寄存器 | 是否允许选择 |
| --: | ----------- | ----------- | ------ |
|   0 | EAX         | RAX         | 是      |
|   1 | ECX         | RCX         | 是      |
|   2 | EDX         | RDX         | 是      |
|   3 | EBX         | RBX         | 是      |
|   4 | ESP         | RSP         | 排除     |
|   5 | EBP         | RBP         | 排除     |
|   6 | ESI         | RSI         | 是      |
|   7 | EDI         | RDI         | 是      |
|   8 | —           | R8          | 是      |
|   9 | —           | R9          | 是      |
|  10 | —           | R10         | 是      |
|  11 | —           | R11         | 是      |
|  12 | —           | R12         | 是      |
|  13 | —           | R13         | 是      |
|  14 | —           | R14         | 是      |
|  15 | —           | R15         | 是      |

样本还要求必须选中以下寄存器中的其中一个：

| 架构  | 必须至少选中一个            |
| --- | ------------------- |
| x86 | EBX、ESI、EDI         |
| x64 | RBX、RSI、RDI、R12～R15 |

之后将这些寄存器保存为一个寄存器池，需要临时使用的时候取出编号，结束后归还，类似栈的形式。

后续继续解密出 5 类 api 函数，后续用于构建调用这些 api 函数的代码。

1. VirtualAlloc
2. kernel32.dll
3. GlobalAlloc
4. LocalAlloc
5. VirtualProtect

接下来进入 run_maker 函数。这里会根据目标构建恶意代码。结合被感染样本，可以理解里面代码的大致流程。由于样本代码生成和写入的逻辑实在太过复杂，这里就不继续分析了，如果各位师傅实在感兴趣，可以自行研究。代码生成的过程还插入了很多花指令和反逆向分析的手段。

![image.png|604](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261122154504.png)

![image.png|237](https://cloud-map-bed-1351541725.cos.ap-nanjing.myqcloud.com/pic/20261122154901.png)

后续会将生成的代码 shellcode 插入目标的 cc 处并通过 jmp 连接，最后劫持入口，让 oep 进入插入的 shellcode 流程。

# 入口劫持手法总结

下面按照样本中劫持的顺序来总结入口劫持的手段。

第一种采用了 TLS 回调重定向的方式。这里采用的是修改回调数组项，不是直接覆盖原函数的机器码。原理是模块加载前会调用注册的 TLS 回调函数，攻击者可以劫持修改注册的第一个回调函数把流程引入自己想要的恶意逻辑种。

第二种采用了 API 相关代码的 HOOK，由于之前的 api 扫描直接调用会记录次数，样本内置了一个打分机制，会根据调用次数评分。当一个 api 函数的评分超过阈值时，样本会 HOOK 这个函数进入恶意流程。

```txt
改之前 宿主 .text @RVA 0 x 1000 (文件偏移 0 x 800):

FF 15 xx xx xx xx        call qword ptr [__imp_send]     ← 正常调 send

改之后:

E9 xx xx xx xx           jmp 嵌入入口

其中 rel 32 = 嵌入入口 RVA - 5 - 0 x 1000
```

第三种也就是当前感染程序的这种，如果入口 oep 中存在 `E8 | 位移(4B)  CALL xxx` 直接修改 call 调用的地址到嵌入的恶意逻辑

第四种是利用 windows 的控制流保护（CFG），先查 DllCharacteristics & 0x4000（IMAGE_DLLCHARACTERISTICS_GUARD_CF，sub18000880A）确认宿主开了 CFG。

而 CFG 是 Windows 的控制流完整性（CFI）缓解措施（VS 2015+/Win 8.1 Update 3 引入），专门防"劫持间接调用"这类漏洞利用。CFG 的思路是：间接调用的目标必须提前登记在"合法名单"里，否则直接终止进程。PE 文件中的结构大致如下所示：

```txt
IMAGE_OPTIONAL_HEADER
  └─ DllCharacteristics  bit 0x4000 = IMAGE_DLLCHARACTERISTICS_GUARD_CF   CFG开启标识
  └─ DataDirectory[10] = Load Config 目录
       IMAGE_LOAD_CONFIG_DIRECTORY:
         ├─ GuardFlags           (0x100=INSTRUMENTED 编译插桩; 0x400=表存在)
         ├─ GuardCFFunctionTable → RVA, 指向一张"合法间接调用目标表"
         ├─ GuardCFFunctionCount → 表条目数
         └─ GuardCFCheck/DispatchFunctionPointer (系统校验函数地址)
GuardCFFunctionTable = 按 RVA 排序的 4 字节条目数组（可选每条目带 1 字节 flags），列出"所有允许被间接调用的函数地址"。
```

具体流程可以按照下面的代码理解，原理是编译时动态插桩，在间接调用时先调用检测函数。

```asm
宿主:  mov  rax, [vtable+0x18]
       call rax                     ; 间接调用
	   
编译插桩后:
       mov  rax, [vtable+0x18]
       call _guard_dispatch_icall   ; 检查目标地址是否可靠
	   
_guard_dispatch_icall:
       用目标地址查 GFIDS 位图(加载时按 GuardCFFunctionTable 构建)
       ├─ 位=1 → 合法, 正常跳到目标
       └─ 位=0 → 触发 fast-fail (int 29h), 进程直接终止
```

而样本就是看中了修改 GuardCFFunctionTable 的方式，将恶意代码的 RVA 注册进入表中，这样间接调用时就不会触发报警。

第五种也就是 inline hook，直接保存入口点 5 字节数据，修改为跳转逻辑，最后再恢复。