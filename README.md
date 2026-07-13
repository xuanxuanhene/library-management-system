# 图书馆管理系统

> 基于 Python + Flask + SQLite + Bootstrap 的图书馆管理系统课程设计项目

---

## 项目概述

一个功能完整的图书馆管理系统，支持三种角色（管理员、图书管理员、读者），涵盖图书编目、借阅归还、预约续借、读者管理、统计分析、系统日志等完整业务流程。

### 技术栈

| 模块 | 技术 |
|------|------|
| 后端框架 | Flask (Python) |
| 数据库 | SQLite（零配置，单文件） |
| 前端 | HTML5 + Jinja2 模板 + Bootstrap 5 |
| 样式/图标 | Bootstrap Icons |
| 认证 | Session + Werkzeug 密码哈希 |

### 目录结构

```
library_system/
├── app.py                 # Flask 主应用（路由、业务逻辑）
├── config.py              # 配置文件（开发/生产/测试环境）
├── init_db.py             # 数据库初始化及示例数据
├── run.bat                # Windows 一键启动
├── requirements.txt       # Python 依赖
├── templates/             # Jinja2 模板
│   ├── base.html          # 主框架（导航栏、页脚、消息提示）
│   ├── login.html         # 登录页
│   ├── register.html      # 注册页
│   ├── forgot_password.html # 忘记密码
│   ├── dashboard.html     # 工作台（首页）
│   ├── error.html         # 错误页
│   ├── profile.html       # 个人资料/修改密码
│   ├── settings.html      # 系统参数设置
│   ├── logs.html          # 系统操作日志
│   ├── reports.html       # 统计报表
│   ├── announcements.html # 公告管理
│   ├── categories.html    # 图书分类管理
│   ├── favorites.html     # 我的收藏
│   ├── wishlist.html      # 心愿单
│   ├── achievements.html  # 成就系统
│   ├── books/
│   │   ├── list.html      # 图书检索列表
│   │   ├── detail.html    # 图书详情
│   │   ├── edit.html      # 新增/编辑图书
│   │   └── import.html    # 批量导入图书
│   ├── borrows/
│   │   ├── list.html      # 借还管理
│   │   └── my.html        # 我的借阅与预约
│   ├── fines/
│   │   ├── list.html      # 罚款管理
│   │   └── my.html        # 我的罚款
│   ├── membership/
│   │   ├── index.html     # 会员中心
│   │   ├── buy.html       # 开通会员
│   │   ├── settings.html  # 会员管理（管理员）
│   │   └── tier_form.html # 会员等级表单
│   └── users/
│       ├── list.html      # 用户列表
│       ├── detail.html    # 用户详情
│       └── edit.html      # 新增/编辑用户
└── static/
    ├── css/style.css      # 自定义样式
    ├── js/main.js         # 前端交互脚本
    └── uploads/           # 上传文件目录（运行时生成）
```

---

## 快速开始

### 方式一：Windows 一键启动

直接双击 `run.bat` 即可启动（自动安装依赖、初始化数据库、启动服务）。

### 方式二：命令行启动

```bash
cd library_system
pip install flask           # 安装依赖
python init_db.py           # 初始化数据库和示例数据
python app.py               # 启动服务
```

启动后访问：**http://127.0.0.1:5000**

---

## 预置账号

首次运行会自动创建以下演示账号（可登录后修改）：

| 角色 | 用户名 | 密码 | 权限 |
|------|--------|------|------|
| 超级管理员 | admin | admin123 | 全部功能 + 系统设置 + 操作日志 |
| 图书管理员 | lib01 | lib123 | 图书管理、借还操作、读者管理 |
| 读者 | reader01 | r123 | 检索图书、借阅、预约、查看自己的记录 |
| 读者 | reader02 | r123 | 同上 |
| 读者 | reader03 | r123 | 同上 |

系统会预置 8 个图书分类、15 册示例图书以及若干公告。

---

## 核心功能

### 1. 用户与角色系统

- **三级角色**：管理员 / 图书管理员 / 读者
- **密码加密存储**：基于 werkzeug.security 的加盐哈希
- **账号冻结/解冻**：管理员可临时禁用账号
- **个人资料管理**：每位用户可修改个人信息及密码
- **最大借阅册数**：按用户独立配置，超出则禁止借出

### 2. 图书管理

- 图书新增、编辑、删除（仅管理员）
- 按 **书名 / 作者 / ISBN** 关键字检索
- 按**分类**筛选
- 记录 ISBN、出版社、出版年份、馆藏位置
- 同一图书可有多册（total_copies / available_copies 分别管理）

### 3. 借阅与归还

- 选择读者 + 图书快速登记借出
- 到期提醒（红色标识逾期记录）
- 一键归还，自动计算逾期天数和罚款金额
- 续借功能（延长应还日期）
- 借阅状态：借阅中 / 已归还 / 已逾期 / 丢失

### 4. 预约系统

- 当图书全部借出后，读者可发起预约
- 预约自动 7 天后过期
- 读者可主动取消预约

### 5. 分类管理

- 动态增删分类
- 显示每类下的图书数量
- 删除分类前自动校验是否仍有图书

### 6. 公告系统

- 管理员/馆员发布公告
- 首页右侧展示最新公告摘要

### 7. 统计报表

- **热门图书 TOP 10**：基于借阅次数
- **借阅活跃读者**：按逾期次数/累计罚款排序
- **近 12 个月借阅趋势**：按月汇总的柱状图可视化

### 8. 系统设置

- 系统名称
- 默认借阅天数
- 逾期日罚款金额
- 读者默认最大可借册数

### 9. 操作日志

- 自动记录登录、登出、借还、新增图书、编辑用户等关键操作
- 仅管理员可见，便于审计追溯

---

## 数据库设计（核心表结构）

### users（用户表）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 主键 |
| username | TEXT UNIQUE | 登录用户名 |
| password | TEXT | 加盐哈希后的密码 |
| role | TEXT | admin / librarian / reader |
| real_name | TEXT | 真实姓名 |
| phone / email | TEXT | 联系方式 |
| max_borrow | INTEGER | 最大可借册数（默认 5） |
| status | TEXT | active / frozen |
| created_at | TEXT | 创建时间 |

### books（图书表）
- id, isbn, title, author, publisher, publish_year
- category_id（外键 → categories）
- location（馆藏位置）
- total_copies, available_copies（馆藏总数 / 当前可借数）
- description

### categories（分类表）
- id, name, description

### borrows（借阅记录表）
- id, user_id (FK), book_id (FK)
- borrow_date, due_date, return_date
- operator_id（办理该记录的馆员）
- status: borrowed / returned / overdue / lost
- fine: 罚款金额

### reservations（预约表）
- id, user_id, book_id, reserve_date, expire_date, status

### announcements（公告）
- id, title, content, author_id, created_at

### operation_logs（操作日志）
- id, user_id, action, detail, created_at

### settings（系统参数）
- key (PK), value

---

## 业务规则（Business Rules）

1. **最大册数校验**：借出时检查该读者当前借阅中册数 < max_borrow
2. **可借册数校验**：借出时检查图书 available_copies > 0
3. **自动同步库存**：借出时 -1，归还时 +1，避免超借
4. **逾期罚款计算**：逾期天数 × 日罚款单价
5. **预约自动满足**：读者预约某书后，当他成功借出时，该预约自动标记为 fulfilled
6. **删除校验**：图书/分类删除前检查是否存在未归还借阅，禁止连带删除

---

## 权限控制

| 操作 | 管理员 | 馆员 | 读者 |
|------|--------|------|------|
| 登录 | ✅ | ✅ | ✅ |
| 查看/检索图书 | ✅ | ✅ | ✅ |
| 新增/编辑图书 | ✅ | ✅ | ❌ |
| 删除图书 | ✅ | ❌ | ❌ |
| 借还登记 | ✅ | ✅ | ❌ |
| 续借 | ✅ | ✅ | ❌ |
| 用户管理 | ✅ | ✅(只读) | ❌ |
| 冻结用户 | ✅ | ❌ | ❌ |
| 分类管理 | ✅ | ✅ | ❌ |
| 公告发布 | ✅ | ✅ | ❌ |
| 查看报表 | ✅ | ✅ | ❌ |
| 系统日志 | ✅ | ❌ | ❌ |
| 系统设置 | ✅ | ❌ | ❌ |
| 预约图书 | ✅ | ✅ | ✅ |
| 查看自己借阅 | ✅ | ✅ | ✅ |

---

## 界面截图描述

- **登录页**：渐变紫色背景 + 居中卡片 + 演示账号提示
- **工作台**：顶部 4 个数据卡片（馆藏总数、可借册数、注册读者、借阅中），下方左侧近期借还表，右侧分类进度条和最新公告
- **图书检索**：响应式表格 + 搜索栏 + 分类下拉，可借数量以绿/红徽章展示
- **借还管理**：左侧借出登记表单，右侧筛选/列表，支持一键归还与续借
- **报表页**：热门排行、活跃读者、借阅趋势（CSS 柱状图）
- **响应式**：适配桌面、平板、手机三种尺寸（Bootstrap 5 Grid）

---

## 扩展与改进建议

如想进一步完善课程设计（非必需），可考虑：
1. 图书封面图片上传（使用 Flask 的 `request.files` + static 存储）
2. Excel 报表导出（openpyxl / pandas）
3. 读者注册自助 + 邮箱验证
4. 逾期邮件提醒（需 SMTP 配置）
5. 图书评论/评分
6. 多条件高级搜索（按出版社、年份区间等）
7. SQLAlchemy ORM 重构（替代当前原生 sqlite3）

---

## 常见问题

**Q: 忘记管理员密码怎么办？**
A: 删除 `library.db` 后重新运行 `init_db.py`，会重建默认账号。

**Q: 想清空所有数据重新演示？**
A: 删除 `library.db` 后运行 `python init_db.py`。

**Q: 启动时提示端口被占用？**
A: 修改 `app.py` 末尾 `app.run(port=5000)` 中的端口号。

**Q: 如何在局域网内其他电脑访问？**
A: 将 `app.run(host="127.0.0.1")` 改为 `app.run(host="0.0.0.0")`。

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。

## 开发者信息

本项目为图书馆管理系统课程设计，纯 Python 实现，无任何第三方前端构建工具，开箱即用。

© 2026 Library Management System
