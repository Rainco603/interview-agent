# -*- coding: utf-8 -*-
"""基于领域术语库与题型模板的合成面试题生成器。

用途：人工题库（192 题）规模较小，按题目留出后字符级模型难以覆盖全部领域术语。
本模块为每个岗位方向维护核心术语表，并按 7 种题型提供句式模板，
组合生成带「方向 + 题型」标签的合成题目，用于扩充分类模型训练语料。

注意：合成数据仅用于训练；模型测试集以人工整理的真实面试题留出集为准。
"""
import random

# 每个方向的核心术语（覆盖该方向高频考点）
TERMS = {
    "java": [
        "Java", "JDK", "JRE", "JVM", "基本数据类型", "equals方法", "String", "StringBuilder",
        "ArrayList", "LinkedList", "HashMap", "面向对象", "接口", "抽象类", "HashMap扩容",
        "ConcurrentHashMap", "synchronized", "ReentrantLock", "锁升级", "volatile",
        "Java内存模型", "JVM内存区域", "垃圾回收", "GC算法", "线程池", "Spring", "IoC",
        "AOP", "Bean生命周期", "类加载机制", "双亲委派模型", "SpringBoot自动配置",
        "动态代理", "ThreadLocal", "CountDownLatch", "CyclicBarrier", "Semaphore",
        "分布式锁", "接口幂等性", "异常体系", "泛型", "反射机制", "注解", "集合框架",
        "多线程", "并发编程", "死锁", "内存泄漏", "设计模式", "微服务", "分布式事务",
    ],
    "frontend": [
        "前端", "HTML", "CSS", "JavaScript", "盒模型", "水平垂直居中", "块级元素", "行内元素",
        "var", "let", "const", "数据类型", "事件冒泡", "事件委托", "原型链", "闭包",
        "this指向", "作用域", "变量提升", "Promise", "async", "await", "事件循环",
        "防抖", "节流", "重排", "重绘", "跨域", "CORS", "Vue", "Vue2响应式", "Vue3响应式",
        "生命周期", "组件通信", "diff算法", "key的作用", "React", "虚拟DOM", "Fiber架构",
        "前端性能优化", "XSS", "CSRF", "Webpack", "Vite", "分片上传", "断点续传",
        "深拷贝", "浏览器缓存", "前端安全", "模块化", "路由守卫", "状态管理", "Pinia",
        "浏览器渲染流程", "CSS选择器", "Flex布局", "Grid布局", "HTTP请求",
    ],
    "algorithm": [
        "算法", "数据结构", "数组", "链表", "栈", "队列", "哈希表", "哈希冲突", "二分查找", "冒泡排序",
        "选择排序", "插入排序", "快速排序", "归并排序", "二叉树", "前序遍历", "中序遍历",
        "后序遍历", "层序遍历", "二叉搜索树", "AVL树", "红黑树", "堆", "TopK问题",
        "动态规划", "贪心算法", "回溯算法", "BFS", "DFS", "图", "Dijkstra算法", "Floyd算法",
        "时间复杂度", "空间复杂度", "KMP算法", "并查集", "单调栈", "单调队列", "滑动窗口",
        "Trie字典树", "海量数据处理", "LRU缓存", "递归", "分治算法", "双指针", "位运算",
        "字符串匹配", "最小生成树", "最短路径", "排序算法稳定性", "链表反转",
    ],
    "os": [
        "操作系统", "Linux", "进程", "线程", "进程状态", "进程调度算法", "死锁", "虚拟内存", "分页", "分段",
        "页面置换算法", "FIFO", "LRU置换", "同步", "互斥", "临界区", "信号量", "PV操作",
        "进程间通信", "管道", "消息队列", "共享内存", "读写锁", "条件变量", "缺页中断",
        "抖动", "用户态", "内核态", "系统调用", "中断", "异常", "银行家算法", "Linux命令",
        "多级反馈队列", "写时复制", "零拷贝", "IO模型", "select", "poll", "epoll",
        "水平触发", "边缘触发", "上下文切换", "磁盘调度算法", "协程", "内存管理",
        "地址转换", "快表TLB", "线程同步", "僵尸进程", "守护进程",
    ],
    "network": [
        "计算机网络", "网络协议", "OSI七层模型", "TCP/IP模型", "TCP", "UDP", "三次握手", "四次挥手", "TIME_WAIT",
        "HTTP", "HTTPS", "TLS握手", "HTTP状态码", "GET请求", "POST请求", "DNS解析",
        "可靠传输", "拥塞控制", "慢启动", "滑动窗口", "流量控制", "HTTP/1.1", "HTTP/2",
        "HTTP/3", "强缓存", "协商缓存", "Cookie", "Session", "Token", "JWT", "URL",
        "ARP协议", "ICMP协议", "DHCP", "TCP粘包", "拆包", "对称加密", "非对称加密",
        "数字签名", "负载均衡", "CDN", "SQL注入", "XSS攻击", "CSRF攻击", "中间人攻击",
        "sendfile", "QUIC协议", "网络安全", "网关", "路由器", "交换机", "端口",
    ],
    "database": [
        "数据库", "MySQL", "关系型数据库", "NoSQL", "三大范式", "WHERE", "HAVING", "JOIN连接", "索引",
        "索引失效", "事务", "ACID", "隔离级别", "脏读", "不可重复读", "幻读", "B+树",
        "聚簇索引", "非聚簇索引", "回表", "覆盖索引", "行锁", "表锁", "间隙锁",
        "Next-Key Lock", "MVCC", "undo log", "redo log", "binlog", "两阶段提交",
        "EXPLAIN", "慢查询", "分库分表", "垂直拆分", "水平拆分", "Redis", "Redis数据类型",
        "RDB持久化", "AOF持久化", "缓存穿透", "缓存击穿", "缓存雪崩", "Redis分布式锁",
        "过期策略", "内存淘汰", "主从复制", "读写分离", "主从延迟", "深分页", "超卖",
        "乐观锁", "悲观锁", "MySQL", "SQL优化", "数据库设计", "连接池",
    ],
    "ml": [
        "机器学习", "人工智能", "深度学习", "监督学习", "无监督学习", "强化学习", "过拟合", "欠拟合", "偏差",
        "方差", "训练集", "验证集", "测试集", "分类问题", "回归问题", "精确率", "召回率",
        "F1值", "混淆矩阵", "ROC曲线", "AUC", "梯度下降", "线性回归", "逻辑回归",
        "决策树", "ID3", "C4.5", "CART", "随机森林", "GBDT", "XGBoost", "SVM", "KNN",
        "K-Means", "朴素贝叶斯", "特征工程", "标准化", "归一化", "独热编码", "L1正则",
        "L2正则", "反向传播", "神经网络", "CNN卷积神经网络", "卷积层", "池化层", "RNN",
        "LSTM", "GRU", "TextCNN", "损失函数", "交叉熵损失", "MSE损失", "优化器", "Adam",
        "交叉验证", "超参数调优", "类别不平衡", "数据泄露", "模型上线", "数据漂移",
        "可解释性", "集成学习", "聚类算法", "降维",
    ],
    "se": [
        "软件工程", "项目管理", "架构设计", "软件生命周期", "瀑布模型", "敏捷开发", "Scrum", "Git", "分支管理", "需求分析",
        "用例图", "用户故事", "软件测试", "单元测试", "集成测试", "系统测试", "黑盒测试",
        "白盒测试", "测试用例", "等价类划分", "边界值分析", "设计模式", "单例模式",
        "工厂模式", "策略模式", "Code Review", "代码规范", "持续集成", "持续部署", "CI/CD",
        "微服务架构", "单体架构", "RESTful API", "API设计", "ER图", "项目管理", "风险控制",
        "技术选型", "技术文档", "CAP定理", "BASE理论", "Paxos", "Raft", "高可用",
        "高并发", "消息队列", "接口幂等性", "性能优化", "STAR法则", "职业规划", "开源项目",
        "迭代开发", "代码重构", "技术债务", "监控告警", "灰度发布", "自动化测试",
    ],
}

# 按题型组织的句式模板，{term} 为术语，{term2} 为同类第二个术语
TEMPLATES_BY_TYPE = {
    "concept": [
        "什么是{term}？",
        "请简单介绍一下{term}。",
        "{term}是什么？它有什么作用？",
        "请解释{term}的基本概念。",
        "你了解{term}吗？说说它的用途。",
        "请说明{term}的定义和特点。",
        "面试中常问的{term}是什么？",
        "{term}的核心概念有哪些？",
        "请用自己的话解释{term}。",
    ],
    "principle": [
        "请简述{term}的工作原理。",
        "{term}的底层实现机制是什么？",
        "请说明{term}的实现原理。",
        "{term}的核心流程和机制是怎样的？",
        "请谈谈{term}的内部实现。",
        "{term}为什么能解决对应的问题？",
        "请解释{term}背后的原理。",
        "{term}在源码层面是如何实现的？",
        "请说明{term}的运行机制。",
    ],
    "compare": [
        "{term}和{term2}有什么区别？",
        "请对比{term}与{term2}的异同。",
        "{term}和{term2}分别适合什么场景？",
        "请说明{term}的优缺点，并与{term2}比较。",
        "{term}和{term2}在选型时如何权衡？",
        "对比{term}和{term2}的适用范围。",
        "{term}与{term2}有哪些不同点？",
        "请比较{term}和{term2}的优缺点。",
    ],
    "process": [
        "请描述{term}的完整流程。",
        "{term}的执行步骤是怎样的？",
        "如何使用{term}完成一次完整操作？",
        "请说明{term}的配置和使用步骤。",
        "{term}从开始到结束经历哪些过程？",
        "请讲讲{term}的实现步骤。",
        "请梳理{term}的处理流程。",
    ],
    "design": [
        "如何设计一个基于{term}的系统？",
        "请设计{term}的整体方案。",
        "如何保证{term}在高并发下的正确性？",
        "请给出{term}的架构设计思路。",
        "如果让你实现{term}，你会如何设计？",
        "如何用{term}解决实际业务中的问题？",
        "请设计一个使用{term}的高可用方案。",
        "请说明{term}的系统设计要点。",
    ],
    "troubleshoot": [
        "线上{term}出现性能瓶颈如何排查？",
        "{term}导致的故障如何定位和恢复？",
        "如何优化{term}的性能？",
        "{term}在高并发下出现问题如何处理？",
        "请说明{term}常见的线上问题及排查思路。",
        "{term}出现异常时如何定位根因？",
        "如何对{term}进行调优？",
    ],
    "coding": [
        "请手写{term}的核心实现。",
        "用代码实现{term}的基本功能。",
        "请写出{term}的算法实现。",
        "编程实现{term}，并说明时间复杂度。",
        "请用代码实现{term}的关键逻辑。",
        "请手写一个{term}的示例程序。",
    ],
}


def generate_for_category(category, n_per_type=55, seed=42):
    """为单个方向生成合成题目，返回 [{text, category, qtype, difficulty}]。"""
    rng = random.Random(seed + hash(category) % 100000)
    terms = TERMS[category]
    rows = []
    for qtype, templates in TEMPLATES_BY_TYPE.items():
        count = 0
        attempts = 0
        while count < n_per_type and attempts < n_per_type * 12:
            attempts += 1
            tpl = rng.choice(templates)
            term = rng.choice(terms)
            if "{term2}" in tpl:
                term2 = rng.choice([t for t in terms if t != term])
                text = tpl.format(term=term, term2=term2)
            else:
                text = tpl.format(term=term)
            rows.append({"text": text, "category": category, "qtype": qtype, "difficulty": 2})
            count += 1
    return rows


def generate_all(seed=42, n_per_type=55):
    all_rows = []
    for cat in TERMS:
        all_rows.extend(generate_for_category(cat, n_per_type, seed))
    random.Random(seed).shuffle(all_rows)
    return all_rows


if __name__ == "__main__":
    from collections import Counter
    rows = generate_all()
    print("合成题目总数：", len(rows))
    print("方向分布：", dict(Counter(r["category"] for r in rows)))
    print("题型分布：", dict(Counter(r["qtype"] for r in rows)))
    for r in rows[:10]:
        print(r["qtype"], r["category"], r["text"])
