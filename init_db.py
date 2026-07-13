"""
图书馆管理系统 - 数据库初始化脚本
运行后会在项目目录下生成 library.db 以及示例数据
"""
import sqlite3
import os
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

DB_PATH = os.path.join(os.path.dirname(__file__), "library.db")


def create_tables(cursor):
    # 用户表：管理员 / 图书管理员 / 普通读者
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'reader',   -- admin / librarian / reader
        real_name TEXT,
        phone TEXT,
        email TEXT,
        max_borrow INTEGER DEFAULT 5,          -- 最大可借数量
        status TEXT DEFAULT 'active',          -- active / frozen
        avatar TEXT,                          -- 头像相对路径
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    # 图书分类
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT
    )""")

    # 图书信息
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS books (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        isbn TEXT UNIQUE,
        title TEXT NOT NULL,
        author TEXT,
        publisher TEXT,
        publish_year INTEGER,
        category_id INTEGER,
        location TEXT,                       -- 馆藏位置，如 A-2-3
        total_copies INTEGER DEFAULT 1,      -- 总馆藏册数
        available_copies INTEGER DEFAULT 1,  -- 当前可借册数
        description TEXT,
        cover TEXT,                          -- 封面 URL（可选）
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (category_id) REFERENCES categories(id)
    )""")

    # 借阅记录
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS borrows (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        borrow_date TEXT NOT NULL,
        due_date TEXT NOT NULL,             -- 应还日期
        return_date TEXT,                   -- 实际归还日期
        operator_id INTEGER,                -- 办理借出操作的管理员 id
        return_operator_id INTEGER,
        status TEXT DEFAULT 'borrowed',     -- borrowed / returned / overdue / lost
        fine REAL DEFAULT 0,                -- 罚款金额
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (book_id) REFERENCES books(id)
    )""")

    # 预约记录
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS reservations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        reserve_date TEXT NOT NULL,
        expire_date TEXT NOT NULL,
        status TEXT DEFAULT 'pending',      -- pending / fulfilled / cancelled / expired
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (book_id) REFERENCES books(id)
    )""")

    # 公告/通知
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS announcements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        content TEXT,
        author_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    # 系统操作日志
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS operation_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT,
        detail TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )""")

    # 系统参数
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )""")

    # 图书收藏（读者书架）
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS favorites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, book_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (book_id) REFERENCES books(id)
    )""")

    # 图书评分
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS ratings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        score INTEGER NOT NULL CHECK (score >= 1 AND score <= 5),
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, book_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (book_id) REFERENCES books(id)
    )""")

    # 图书评论
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (book_id) REFERENCES books(id)
    )""")

    # 会员等级（卡种）
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS member_tiers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price REAL NOT NULL DEFAULT 0,
        duration_days INTEGER NOT NULL DEFAULT 365,
        max_borrow INTEGER NOT NULL DEFAULT 5,
        discount_rate REAL NOT NULL DEFAULT 1.0,
        description TEXT,
        color TEXT DEFAULT '#4a8d64',
        is_active INTEGER DEFAULT 1,
        sort_order INTEGER DEFAULT 0
    )""")

    # 会员订单
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS member_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_no TEXT UNIQUE NOT NULL,
        user_id INTEGER NOT NULL,
        tier_id INTEGER NOT NULL,
        tier_name TEXT,
        amount REAL NOT NULL,
        status TEXT DEFAULT 'pending',
        pay_method TEXT,
        alipay_trade_no TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        paid_at TEXT,
        expire_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(tier_id) REFERENCES member_tiers(id)
    )""")

    # 补齐 users 会员字段
    cursor.execute("PRAGMA table_info(users)")
    cols = [row[1] for row in cursor.fetchall()]
    for col in ("member_tier_id", "member_level", "member_expire_at"):
        if col not in cols:
            try:
                cursor.execute(f"ALTER TABLE users ADD COLUMN {col} TEXT")
            except Exception:
                pass


def insert_sample_data(cursor):
    # 系统参数
    settings = [
        ("library_name", "智慧图书馆管理系统"),
        ("borrow_days", "30"),
        ("renew_times", "1"),
        ("fine_per_day", "0.5"),
        ("max_borrow_default", "5"),
        ("alipay_app_id", ""),
        ("alipay_private_key", ""),
        ("alipay_public_key", ""),
        ("alipay_notify_base_url", ""),
        ("alipay_sandbox", "1"),
        ("membership_enabled", "1"),
    ]
    cursor.executemany(
        "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", settings
    )

    # 默认会员等级（卡种）
    tiers = [
        ("青铜会员", 9.9, 365, 5, 1.0, "基础权益，入门首选，最大可借 5 册", "#a8b5a8", 1, 1),
        ("白银会员", 29.9, 365, 10, 0.9, "热门权益，最大可借 10 册，享 9 折优惠", "#b8b8c9", 1, 2),
        ("黄金会员", 59.9, 365, 15, 0.8, "尊贵权益，最大可借 15 册，享 8 折优惠", "#c9a86a", 1, 3),
        ("白金会员", 199.0, 365, 30, 0.7, "顶级权益，最大可借 30 册，享 7 折优惠", "#5fa87c", 1, 4),
    ]
    cursor.executemany(
        "INSERT OR IGNORE INTO member_tiers(name, price, duration_days, max_borrow, discount_rate, description, color, is_active, sort_order) VALUES (?,?,?,?,?,?,?,?,?)",
        tiers,
    )


    # 示例用户
    users = [
        ("admin", generate_password_hash("123456"), "admin", "超级管理员", "13800000001", "admin@lib.com", 10),
        ("lib01", generate_password_hash("123456"), "librarian", "李老师", "13800000002", "lib01@lib.com", 5),
        ("reader01", generate_password_hash("123456"), "reader", "张三", "13800000003", "zhangsan@lib.com", 5),
        ("reader02", generate_password_hash("123456"), "reader", "李四", "13800000004", "lisi@lib.com", 5),
        ("reader03", generate_password_hash("123456"), "reader", "王五", "13800000005", "wangwu@lib.com", 5),
    ]
    for u in users:
        cursor.execute(
            "SELECT id FROM users WHERE username=?", (u[0],)
        )
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO users(username, password, role, real_name, phone, email, max_borrow) VALUES (?,?,?,?,?,?,?)", u
            )

    # 示例分类
    categories = [
        ("计算机科学", "编程、算法、人工智能、数据科学相关书籍"),
        ("文学小说", "中外经典文学作品与小说"),
        ("历史人文", "历史、哲学、社会科学"),
        ("自然科学", "数学、物理、化学、生物"),
        ("经济管理", "经济学、管理学、金融学"),
        ("外语学习", "英语、日语等外语教材与读物"),
        ("艺术设计", "绘画、音乐、建筑、设计"),
        ("少儿读物", "适合儿童的图书与绘本"),
    ]
    for c in categories:
        cursor.execute("SELECT id FROM categories WHERE name=?", (c[0],))
        if not cursor.fetchone():
            cursor.execute("INSERT INTO categories(name, description) VALUES (?, ?)", c)

    # 示例图书
    books = [
        ("9787111544937", "算法导论（原书第3版）", "Thomas H.Cormen", "机械工业出版社", 2013, 1, "A-1-01", 3, 3, "经典算法教材，系统介绍计算机算法与数据结构。"),
        ("9787115428028", "Python编程：从入门到实践", "Eric Matthes", "人民邮电出版社", 2016, 1, "A-1-02", 5, 5, "面向初学者的 Python 编程入门书。"),
        ("9787020002207", "红楼梦", "曹雪芹", "人民文学出版社", 1996, 2, "B-1-01", 4, 4, "中国古典文学四大名著之一。"),
        ("9787544255127", "活着", "余华", "作家出版社", 2012, 2, "B-2-03", 6, 6, "当代中国文学经典作品。"),
        ("9787108036506", "万历十五年", "黄仁宇", "生活·读书·新知三联书店", 2006, 3, "C-1-01", 2, 2, "以大历史观看明代的关键一年。"),
        ("9787544270878", "人类简史：从动物到上帝", "尤瓦尔·赫拉利", "中信出版社", 2014, 3, "C-2-01", 3, 3, "全球畅销的人类历史著作。"),
        ("9787115546081", "深度学习", "Ian Goodfellow", "人民邮电出版社", 2017, 1, "A-2-01", 2, 2, "深度学习领域权威教科书。"),
        ("9787111217046", "代码整洁之道", "Robert C.Martin", "机械工业出版社", 2009, 1, "A-1-03", 3, 3, "讲解编写高质量代码的原则与实践。"),
        ("9787302537281", "线性代数及其应用", "David C.Lay", "清华大学出版社", 2019, 4, "D-1-01", 2, 2, "工程与科学领域常用的线性代数教材。"),
        ("9787508661229", "经济学原理", "曼昆", "北京大学出版社", 2015, 5, "E-1-01", 3, 3, "经济学入门经典教材。"),
        ("9787513327114", "原则", "瑞·达利欧", "中信出版社", 2018, 5, "E-2-02", 2, 2, "桥水基金创始人的人生与工作原则。"),
        ("9787513593892", "新概念英语（新版）1", "L.G.Alexander", "外语教学与研究出版社", 2019, 6, "F-1-01", 4, 4, "经典英语学习教材第一册。"),
        ("9787559628337", "认知觉醒", "周岭", "人民邮电出版社", 2020, 3, "C-3-01", 3, 3, "自我提升与认知科学畅销书。"),
        ("9787544293532", "小王子", "圣埃克苏佩里", "人民文学出版社", 2017, 2, "B-3-01", 5, 5, "世界儿童文学经典。"),
        ("9787121362644", "Flask Web开发实战", "李辉", "电子工业出版社", 2019, 1, "A-2-02", 2, 2, "基于 Python 的 Web 框架 Flask 实战教程。"),
    ]
    for b in books:
        cursor.execute("SELECT id FROM books WHERE isbn=?", (b[0],))
        if not cursor.fetchone():
            cursor.execute(
                """INSERT INTO books(isbn, title, author, publisher, publish_year,
                category_id, location, total_copies, available_copies, description)
                VALUES (?,?,?,?,?,?,?,?,?,?)""", b
            )

    # 示例公告
    cursor.execute("SELECT COUNT(*) FROM announcements")
    if cursor.fetchone()[0] == 0:
        cursor.executemany(
            "INSERT INTO announcements(title, content, author_id) VALUES (?,?,?)",
            [
                ("欢迎使用图书馆管理系统", "本系统支持图书查询、借阅、预约、续借等功能。所有演示账号默认密码均为 123456。", 1),
                ("关于寒假闭馆的通知", "寒假期间图书馆调整开放时间，具体请关注公众号。", 1),
                ("新增一批计算机类图书", "本次新增 50 册最新计算机相关图书，欢迎借阅。", 2),
            ]
        )

    # 模拟借阅记录（演示用）
    now = datetime.now()
    sample_borrows = [
        (3, 2, (now - timedelta(days=10)).strftime("%Y-%m-%d"), (now + timedelta(days=20)).strftime("%Y-%m-%d")),
        (3, 5, (now - timedelta(days=35)).strftime("%Y-%m-%d"), (now - timedelta(days=5)).strftime("%Y-%m-%d")),
        (4, 3, (now - timedelta(days=3)).strftime("%Y-%m-%d"), (now + timedelta(days=27)).strftime("%Y-%m-%d")),
        (5, 8, (now - timedelta(days=50)).strftime("%Y-%m-%d"), (now - timedelta(days=20)).strftime("%Y-%m-%d")),
    ]
    cursor.execute("SELECT COUNT(*) FROM borrows")
    if cursor.fetchone()[0] == 0:
        for uid, bid, b_date, d_date in sample_borrows:
            cursor.execute(
                """INSERT INTO borrows(user_id, book_id, borrow_date, due_date, operator_id, status)
                VALUES (?,?,?,?,?,?)""",
                (uid, bid, b_date, d_date, 1, "borrowed")
            )
            # 同步减少可借册数
            cursor.execute("UPDATE books SET available_copies = available_copies - 1 WHERE id=?", (bid,))

    # 示例收藏
    favs = [(3, 1), (3, 3), (4, 2), (4, 5), (5, 8)]
    for uid, bid in favs:
        cursor.execute(
            "INSERT OR IGNORE INTO favorites(user_id, book_id) VALUES (?,?)", (uid, bid)
        )

    # 示例评分
    ratings = [(3, 1, 5), (3, 3, 4), (4, 2, 5), (4, 5, 3), (5, 8, 4), (5, 1, 5)]
    for uid, bid, sc in ratings:
        cursor.execute(
            "INSERT OR IGNORE INTO ratings(user_id, book_id, score) VALUES (?,?,?)", (uid, bid, sc)
        )

    # 示例评论
    comments = [
        (3, 1, "写得非常棒，算法讲得很清晰！"),
        (3, 3, "经典文学作品，推荐阅读。"),
        (4, 2, "非常适合 Python 初学者，练习题有解答。"),
        (5, 8, "工程化必读，让我对整洁代码有了全新认识。"),
        (5, 1, "每章都有例题，内容详实。"),
    ]
    for uid, bid, content in comments:
        cursor.execute(
            "INSERT INTO comments(user_id, book_id, content) VALUES (?,?,?)", (uid, bid, content)
        )


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    create_tables(cursor)
    insert_sample_data(cursor)
    conn.commit()
    conn.close()
    print(f"数据库初始化完成: {DB_PATH}")


if __name__ == "__main__":
    init_db()
