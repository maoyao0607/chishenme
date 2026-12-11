# 家庭点菜小程序可优化项

扫描基线为 `main` 分支的 `4ff3106`。

| 方向 | 可优化内容 |
|---|---|
| **点单详情性能** | 先展示订单文字、状态和处理按钮，再异步加载图片。合并或限制图片签名请求，避免图片较多时拖慢接受、拒绝和取消操作。[点单详情](../../code/miniprogram/src/pages/order/detail.ts#L24) |
| **菜谱浏览与编辑** | 将手输分类改为分类选择，补齐首页「去点菜」、下拉刷新、加载和空状态。补充图片上传进度、失败重传、作者和时间展示。[菜谱页面设计](../miniprogram-menu-design.md#215-首页--菜谱列表-pageshome) |
| **点单与消息体验** | 为选菜列表补充搜索或分类，加入数量增减控件。完善点单列表的状态和对方信息、收到列表的待处理优先展示，以及消息摘要和失效链接反馈。[点单页面设计](../miniprogram-menu-design.md#218-点菜页-pagesordercreate) · [消息中心设计](../miniprogram-menu-design.md#2113-消息中心-pagesinbox) |
| **家庭与邀请体验** | 补齐邀请人、成员数、有效期及剩余名额的展示，完善小程序码保存引导。评估定期清理或复用失效的六位邀请码，避免历史邀请码长期占用有限号段。[邀请设计](../miniprogram-menu-design.md#214-加入家庭页-pagesjoin) · [邀请码分配](../../code/backend/app/families.py#L141) |
| **原型与实现对齐** | 核对隐私政策和用户协议入口、点单标题、可选抖音标题、字段长度，以及独立引导页面等原型约定。确认取舍后同步页面和文档。[登录原型](../miniprogram-menu-design.md#211-登录页-pageslogin) · [页面设计](../miniprogram-menu-design.md#217-新增编辑菜品-pagesdishedit) |
| **构建与回归自动化** | 在 CI 中运行小程序构建、后端单测和隔离 MySQL 回归。锁定后端验收依赖，处理测试客户端弃用提示。发布检查读取实际产物中的环境和 API 地址，减少上传本地构建的风险。[后端依赖](../../code/backend/requirements.txt#L1) · [发布检查](../../code/backend/app/release_check.py#L45) |
| **后续产品迭代** | 收藏、常点、最近点过、完成标记、定时提醒和历史统计。多家庭归属、成员权限变更和协同编辑需要重新确认业务规则。现有推送服务的复用可在拿到对应代码后评估。[分期路线图](../miniprogram-menu-design.md#17-分期路线图) · [实施范围](../miniprogram-implementation-plan.md#1-首版交付范围) |
