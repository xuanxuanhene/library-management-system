"""
图书馆管理系统 - Flask 主应用
运行前请先执行 init_db.py 初始化数据库
"""
import os
import csv
import sqlite3
import uuid
import logging
import re
import html
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, g, abort, jsonify
)
from werkzeug.security import check_password_hash, generate_password_hash

# 导入配置
from config import get_config

# 加载配置
config = get_config()
BASE_DIR = config.BASE_DIR
DB_PATH = config.DB_PATH
UPLOAD_FOLDER = config.UPLOAD_FOLDER
ALLOWED_IMAGE = config.ALLOWED_EXTENSIONS

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.config.from_object(config)

# 配置日志系统
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_FILE, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 全局异常处理
@app.errorhandler(404)
def not_found_error(error):
    logger.warning(f"404错误: {request.url} - {error}")
    return render_template('error.html', 
                          error_code=404, 
                          error_message="页面不存在"), 404

@app.errorhandler(500)
def internal_error(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()
    logger.error(f"500错误: {request.url} - {error}", exc_info=True)
    return render_template('error.html', 
                          error_code=500, 
                          error_message="服务器内部错误，请稍后重试"), 500

@app.errorhandler(403)
def forbidden_error(error):
    logger.warning(f"403错误: {request.url} - 权限不足")
    return render_template('error.html', 
                          error_code=403, 
                          error_message="您没有权限访问此页面"), 403

@app.errorhandler(Exception)
def handle_exception(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()
    logger.error(f"未捕获异常: {request.url} - {error}", exc_info=True)
    return render_template('error.html', 
                          error_code=500, 
                          error_message="系统发生错误，请联系管理员"), 500


# ------------------ 文件上传辅助 ------------------
def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE


def save_upload(field_name):
    """保存上传的图片文件，返回相对于 static 的路径，如 uploads/abc.png；无文件返回 None"""
    f = request.files.get(field_name)
    if not f or not f.filename:
        return None
    if not _allowed_file(f.filename):
        flash("仅支持 png、jpg、jpeg、gif、webp、bmp 格式图片", "warning")
        return None
    ext = f.filename.rsplit(".", 1)[1].lower()
    safe_name = f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}.{ext}"
    save_path = os.path.join(UPLOAD_FOLDER, safe_name)
    try:
        f.save(save_path)
    except Exception as e:
        flash(f"保存图片失败：{e}", "danger")
        return None
    return f"uploads/{safe_name}"


# ------------------ CSRF保护机制 ------------------
def generate_csrf_token():
    """生成CSRF令牌"""
    if 'csrf_token' not in session:
        session['csrf_token'] = os.urandom(32).hex()
    return session['csrf_token']

def validate_csrf_token():
    """验证CSRF令牌"""
    token = session.pop('csrf_token', None)
    if not token or token != request.form.get('csrf_token'):
        logger.warning(f"CSRF验证失败: IP={request.remote_addr}, Path={request.path}")
        return False
    return True

def csrf_protected(f):
    """CSRF保护装饰器"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if request.method == "POST":
            if not validate_csrf_token():
                flash("安全验证失败，请重新提交表单", "danger")
                return redirect(request.url or url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

# 将CSRF令牌注入到所有模板中
@app.context_processor
def inject_csrf_token():
    return dict(csrf_token=generate_csrf_token)

# ------------------ 输入验证和安全工具 ------------------
def sanitize_input(text):
    """XSS防护：转义HTML特殊字符"""
    if text is None:
        return None
    return html.escape(str(text), quote=True)

def validate_email(email):
    """验证邮箱格式"""
    if not email:
        return False
    pattern = r'^[\w\.-]+@[\w\.-]+\.\w+$'
    return re.match(pattern, email) is not None

def validate_phone(phone):
    """验证手机号格式"""
    if not phone:
        return False
    pattern = r'^1[3-9]\d{9}$'
    return re.match(pattern, phone) is not None

def validate_password_strength(password):
    """验证密码强度"""
    if not password or len(password) < 6:
        return False, "密码至少需要6位"
    if len(password) > 20:
        return False, "密码不能超过20位"
    
    # 检查密码复杂度（至少包含字母和数字）
    has_letter = re.search(r'[a-zA-Z]', password) is not None
    has_digit = re.search(r'\d', password) is not None
    
    if not (has_letter and has_digit):
        return False, "密码必须包含字母和数字"
    
    return True, "密码强度符合要求"

def validate_username(username):
    """验证用户名格式"""
    if not username or len(username) < 3:
        return False, "用户名至少需要3位"
    if len(username) > 20:
        return False, "用户名不能超过20位"
    if not re.match(r'^[a-zA-Z0-9_]+$', username):
        return False, "用户名只能包含字母、数字和下划线"
    return True, "用户名格式正确"

def validate_isbn(isbn):
    """验证ISBN格式（简单验证）"""
    if not isbn:
        return True  # ISBN可以为空
    # 移除所有非数字字符
    clean_isbn = re.sub(r'[^0-9X]', '', isbn.upper())
    return len(clean_isbn) in [10, 13]

def safe_int(value, default=0):
    """安全转换为整数"""
    try:
        return int(value)
    except (ValueError, TypeError):
        return default

def safe_float(value, default=0.0):
    """安全转换为浮点数"""
    try:
        return float(value)
    except (ValueError, TypeError):
        return default

# ------------------ 分页工具 ------------------
def paginate(sql, params=(), page=None, per_page=None, count_sql=None, count_params=None):
    """通用分页查询，返回 (results, page, total_pages, total_count)"""
    if page is None:
        page = safe_int(request.args.get("page", 1), default=1)
    if per_page is None:
        per_page = max(1, min(100, safe_int(request.args.get("per_page", config.ITEMS_PER_PAGE), default=config.ITEMS_PER_PAGE)))
    if page < 1:
        page = 1

    # 计算总数
    if count_sql is None:
        count_sql = f"SELECT COUNT(*) cnt FROM ({sql})"
    if count_params is None:
        count_params = params
    total = query(count_sql, count_params, one=True)
    total_count = total["cnt"] if total else 0
    total_pages = max(1, (total_count + per_page - 1) // per_page)

    # 查询数据
    offset = (page - 1) * per_page
    results = query(f"{sql} LIMIT {per_page} OFFSET {offset}", params)
    return results, page, total_pages, total_count


# ------------------ 数据库工具 ------------------
def get_db():
    if "db" not in g:
        try:
            g.db = sqlite3.connect(DB_PATH)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
            logger.debug("数据库连接成功")
        except sqlite3.Error as e:
            logger.error(f"数据库连接失败: {e}")
            flash("数据库连接失败，请联系管理员", "danger")
            abort(500)
    return g.db


@app.teardown_appcontext
def close_db(err):
    db = g.pop("db", None)
    if db is not None:
        try:
            db.close()
        except sqlite3.Error as e:
            logger.error(f"数据库关闭失败: {e}")


def query(sql, params=(), one=False):
    """安全的数据库查询函数，带有错误处理"""
    try:
        cursor = get_db().execute(sql, params)
        rows = cursor.fetchall()
        cursor.close()
        result = (rows[0] if rows else None) if one else rows
        logger.debug(f"查询执行成功: {sql[:50]}... 参数: {params}")
        return result
    except sqlite3.Error as e:
        logger.error(f"数据库查询失败: {sql} - 参数: {params} - 错误: {e}")
        flash("数据库查询失败，请稍后重试", "danger")
        return None if one else []


def execute(sql, params=()):
    """安全的数据库执行函数，带有错误处理"""
    try:
        db = get_db()
        db.execute(sql, params)
        db.commit()
        logger.debug(f"执行成功: {sql[:50]}... 参数: {params}")
        return True
    except sqlite3.Error as e:
        logger.error(f"数据库执行失败: {sql} - 参数: {params} - 错误: {e}")
        db.rollback()
        flash("数据库操作失败，请稍后重试", "danger")
        return False

# 简单的内存缓存
_cache = {}

def cache_get(key, default=None):
    """获取缓存"""
    return _cache.get(key, default)

def cache_set(key, value, timeout=300):
    """设置缓存"""
    _cache[key] = {'value': value, 'expire': datetime.now().timestamp() + timeout}

def cache_delete(key):
    """删除缓存"""
    if key in _cache:
        del _cache[key]

def get_cached_categories():
    """获取缓存的分类数据"""
    cache_key = 'categories_all'
    cached = cache_get(cache_key)
    if cached:
        # 检查是否过期
        if cached['expire'] > datetime.now().timestamp():
            return cached['value']
    
    categories = query("SELECT * FROM categories ORDER BY name")
    cache_set(cache_key, categories, timeout=600)  # 缓存10分钟
    return categories

def invalidate_category_cache():
    """使分类缓存失效"""
    cache_delete('categories_all')

# ------------------ 登录鉴权 ------------------
@app.before_request
def load_user():
    g.user = None
    user_id = session.get("user_id")
    if user_id:
        g.user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            flash("请先登录系统", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def staff_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            flash("请先登录系统", "warning")
            return redirect(url_for("login", next=request.path))
        if g.user["role"] not in ("admin", "librarian"):
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            flash("请先登录系统", "warning")
            return redirect(url_for("login", next=request.path))
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapper


# ------------------ 辅助函数 ------------------
def get_setting(key, default=""):
    row = query("SELECT value FROM settings WHERE key=?", (key,), one=True)
    return row["value"] if row else default


def get_fine_per_day():
    try:
        return float(get_setting("fine_per_day", "0.5"))
    except Exception:
        return 0.5


def compute_fine(due_date, return_date=None):
    """根据应还日期计算逾期天数和罚款"""
    due = datetime.strptime(due_date, "%Y-%m-%d")
    now = datetime.strptime(return_date, "%Y-%m-%d") if return_date else datetime.now()
    days = (now.date() - due.date()).days
    if days <= 0:
        return 0, 0
    return days, round(days * get_fine_per_day(), 2)


def log_action(action, detail=""):
    uid = g.user["id"] if g.user else None
    execute("INSERT INTO operation_logs(user_id, action, detail) VALUES (?,?,?)",
            (uid, action, detail))


def role_label(role):
    return {"admin": "管理员", "librarian": "图书管理员", "reader": "读者"}.get(role, role)


def status_label(status):
    labels = {
        "active": "正常", "frozen": "已冻结", "deactivated": "已注销",
        "borrowed": "借阅中", "returned": "已归还",
        "overdue": "已逾期", "lost": "已丢失",
        "pending": "待取书", "fulfilled": "已完成",
        "cancelled": "已取消", "expired": "已过期",
    }
    return labels.get(status, status)


def _library_name():
    try:
        db = get_db()
        row = db.execute("SELECT value FROM settings WHERE key='library_name'").fetchone()
        return row[0] if row else "图书馆管理系统"
    except Exception:
        return "图书馆管理系统"


def _today():
    return datetime.now()


app.jinja_env.globals.update(
    role_label=role_label, status_label=status_label,
    library_name=_library_name(),
    enumerate=enumerate,
    compute_fine=compute_fine,
    today=_today,
    today_str=lambda: datetime.now().strftime("%Y-%m-%d"),
    datetime=datetime,
)


# ================== 会员卡 / 支付宝 模块 ==================

def _activate_membership(user_id, tier_id, paid_amount=None):
    """支付成功后，把指定卡种写入 users.member_*；处理到期日累加"""
    tier = query("SELECT * FROM member_tiers WHERE id=?", (tier_id,), one=True)
    if not tier:
        return None
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if not user:
        return None
    duration = int(tier["duration_days"] or 365)
    now = datetime.now()
    # 如果用户已有未过期会员，在原到期日基础上加 duration_days
    expire_at_str = user["member_expire_at"]
    base_time = now
    if expire_at_str:
        try:
            parsed = datetime.strptime(expire_at_str, "%Y-%m-%d %H:%M:%S")
            if parsed > now:
                base_time = parsed
        except Exception:
            try:
                parsed = datetime.strptime(expire_at_str[:10], "%Y-%m-%d")
                if parsed > now:
                    base_time = parsed
            except Exception:
                pass
    new_expire = base_time + timedelta(days=duration)
    execute(
        "UPDATE users SET member_tier_id=?, member_level=?, member_expire_at=? WHERE id=?",
        (tier["id"], tier["name"], new_expire.strftime("%Y-%m-%d %H:%M:%S"), user_id),
    )
    return {"tier": tier, "expire_at": new_expire}


def membership_level(user=None):
    """读取当前会员等级名，用于模板显示"""
    if user is None:
        user = g.user
    if not user:
        return ""
    level = dict(user).get("member_level") if isinstance(user, (dict,)) else None
    try:
        level = user["member_level"]
    except Exception:
        level = None
    return level or ""


def _is_member_active(user=None):
    if user is None:
        user = g.user
    if not user:
        return False
    expire = None
    try:
        expire = user["member_expire_at"]
    except Exception:
        return False
    if not expire:
        return False
    try:
        return datetime.strptime(expire[:19], "%Y-%m-%d %H:%M:%S") > datetime.now()
    except Exception:
        try:
            return datetime.strptime(expire[:10], "%Y-%m-%d") > datetime.now()
        except Exception:
            return False


# 注入模板可用函数
app.jinja_env.globals.update(
    membership_level=membership_level,
    is_member_active=_is_member_active,
)


# ------------------ 用户侧路由 ------------------
@app.route("/membership")
@login_required
def membership_home():
    enabled = get_setting("membership_enabled", "1") == "1"
    tiers = query("SELECT * FROM member_tiers WHERE is_active=1 ORDER BY sort_order ASC, id ASC")
    # 我当前的卡种
    my_tier_id = None
    try:
        my_tier_id = g.user["member_tier_id"]
    except Exception:
        pass
    my_tier = None
    if my_tier_id:
        my_tier = query("SELECT * FROM member_tiers WHERE id=?", (my_tier_id,), one=True)
    active = _is_member_active(g.user)
    return render_template(
        "membership/index.html",
        enabled=enabled, tiers=tiers, my_tier=my_tier, active=active,
    )


@app.route("/membership/buy/<int:tier_id>", methods=["GET", "POST"])
@login_required
def membership_buy(tier_id):
    if get_setting("membership_enabled", "1") != "1":
        flash("会员功能尚未启用", "warning")
        return redirect(url_for("membership_home"))
    tier = query("SELECT * FROM member_tiers WHERE id=? AND is_active=1", (tier_id,), one=True)
    if not tier:
        flash("卡种不存在或已停用", "danger")
        return redirect(url_for("membership_home"))
    if request.method == "POST":
        # 直接开通会员（无需支付）
        result = _activate_membership(g.user["id"], tier["id"])
        if result:
            flash(f"已成功开通「{tier['name']}」，有效期至 {result['expire_at'].strftime('%Y-%m-%d')} 🎉", "success")
            log_action("开通会员", f"user={g.user['username']}, tier={tier['name']}")
        else:
            flash("开通失败，请稍后重试", "danger")
        return redirect(url_for("membership_home"))
    return render_template("membership/buy.html", tier=tier)


# ------------------ 管理侧路由 ------------------
@app.route("/admin/membership/settings", methods=["GET", "POST"])
@admin_required
@csrf_protected
def membership_admin_settings():
    saved = False
    if request.method == "POST":
        action = request.form.get("action", "")
        if action == "save_settings":
            value = request.form.get("membership_enabled", "1")
            execute("INSERT INTO settings(key, value) VALUES (?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    ("membership_enabled", value))
            saved = True
    settings_map = {}
    for row in query("SELECT * FROM settings"):
        settings_map[row["key"]] = row["value"]
    tiers = query("SELECT * FROM member_tiers ORDER BY sort_order ASC, id ASC")
    stats = {
        "member_count": query("SELECT COUNT(*) c FROM users WHERE member_level IS NOT NULL AND member_level<>''", one=True)["c"],
    }
    if saved:
        flash("设置已保存", "success")
    return render_template("membership/settings.html",
                           settings=settings_map, tiers=tiers, stats=stats)


@app.route("/admin/membership/tiers/new", methods=["GET", "POST"])
@admin_required
@csrf_protected
def membership_tier_new():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        price = float(request.form.get("price", "0") or 0)
        duration_days = int(request.form.get("duration_days", "365") or 365)
        max_borrow = int(request.form.get("max_borrow", "5") or 5)
        discount_rate = float(request.form.get("discount_rate", "1.0") or 1.0)
        description = request.form.get("description", "")
        color = request.form.get("color", "#4a8d64") or "#4a8d64"
        is_active = int(bool(request.form.get("is_active")))
        sort_order = int(request.form.get("sort_order", "0") or 0)
        if not name:
            flash("卡种名称不能为空", "warning")
            return redirect(url_for("membership_tier_new"))
        execute(
            "INSERT INTO member_tiers(name, price, duration_days, max_borrow, discount_rate, description, color, is_active, sort_order) VALUES (?,?,?,?,?,?,?,?,?)",
            (name, price, duration_days, max_borrow, discount_rate, description, color, is_active, sort_order),
        )
        flash("卡种已新增", "success")
        return redirect(url_for("membership_admin_settings"))
    return render_template("membership/tier_form.html", tier=None)


@app.route("/admin/membership/tiers/<int:tier_id>/edit", methods=["GET", "POST"])
@admin_required
@csrf_protected
def membership_tier_edit(tier_id):
    tier = query("SELECT * FROM member_tiers WHERE id=?", (tier_id,), one=True)
    if not tier:
        flash("卡种不存在", "danger")
        return redirect(url_for("membership_admin_settings"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        price = float(request.form.get("price", "0") or 0)
        duration_days = int(request.form.get("duration_days", "365") or 365)
        max_borrow = int(request.form.get("max_borrow", "5") or 5)
        discount_rate = float(request.form.get("discount_rate", "1.0") or 1.0)
        description = request.form.get("description", "")
        color = request.form.get("color", "#4a8d64") or "#4a8d64"
        is_active = int(bool(request.form.get("is_active")))
        sort_order = int(request.form.get("sort_order", "0") or 0)
        execute(
            "UPDATE member_tiers SET name=?, price=?, duration_days=?, max_borrow=?, discount_rate=?, description=?, color=?, is_active=?, sort_order=? WHERE id=?",
            (name, price, duration_days, max_borrow, discount_rate, description, color, is_active, sort_order, tier_id),
        )
        flash("卡种已更新", "success")
        return redirect(url_for("membership_admin_settings"))
    return render_template("membership/tier_form.html", tier=tier)


@app.route("/admin/membership/tiers/<int:tier_id>/delete", methods=["POST"])
@admin_required
@csrf_protected
def membership_tier_delete(tier_id):
    tier = query("SELECT * FROM member_tiers WHERE id=?", (tier_id,), one=True)
    if not tier:
        flash("卡种不存在", "danger")
        return redirect(url_for("membership_admin_settings"))
    execute("DELETE FROM member_tiers WHERE id=?", (tier_id,))
    flash("卡种已删除", "success")
    return redirect(url_for("membership_admin_settings"))


@app.route("/admin/membership/tiers/<int:tier_id>/toggle", methods=["POST"])
@admin_required
@csrf_protected
def membership_tier_toggle(tier_id):
    tier = query("SELECT * FROM member_tiers WHERE id=?", (tier_id,), one=True)
    if not tier:
        flash("卡种不存在", "danger")
        return redirect(url_for("membership_admin_settings"))
    new_state = 0 if tier["is_active"] else 1
    execute("UPDATE member_tiers SET is_active=? WHERE id=?", (new_state, tier_id))
    flash("卡种状态已更新", "success")
    return redirect(url_for("membership_admin_settings"))




@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        account = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        # 支持 用户名 / 手机号 / 邮箱 任一方式登录
        user = (
            query("SELECT * FROM users WHERE username=?", (account,), one=True)
            or query("SELECT * FROM users WHERE phone=?", (account,), one=True)
            or query("SELECT * FROM users WHERE email=?", (account,), one=True)
        )
        if user and check_password_hash(user["password"], password):
            if user["status"] == "frozen":
                flash("该账号已被冻结，请联系管理员", "danger")
                return render_template("login.html")
            if user["status"] == "deactivated":
                flash("该账号已注销，如有疑问请联系管理员", "danger")
                return render_template("login.html")
            session["user_id"] = user["id"]
            session.permanent = True
            log_action("登录", f"用户 {user['username']} 登录")
            flash(f"欢迎回来，{user['real_name'] or user['username']}！", "success")
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("账号或密码错误（可用用户名 / 手机号 / 邮箱登录）", "danger")
    return render_template("login.html")


@app.route("/logout")
def logout():
    log_action("登出")
    session.clear()
    flash("您已安全退出", "info")
    return redirect(url_for("login"))


# ------------------ 读者自助注册 ------------------
@app.route("/register", methods=["GET", "POST"])
@csrf_protected
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        nickname = sanitize_input(request.form.get("nickname", "").strip())
        phone = sanitize_input(request.form.get("phone", "").strip())
        email = sanitize_input(request.form.get("email", "").strip())
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")

        # ========== 基础非空校验 ==========
        if not nickname:
            flash("请填写昵称", "warning")
        elif not phone:
            flash("请填写手机号", "warning")
        elif not email:
            flash("请填写邮箱", "warning")
        elif not password:
            flash("请设置密码", "warning")

        # ========== 格式校验 ==========
        elif not validate_phone(phone):
            flash("手机号格式不正确（示例：13812345678）", "warning")
        elif not validate_email(email):
            flash("邮箱格式不正确（示例：user@example.com）", "warning")
        elif password != password2:
            flash("两次输入的密码不一致", "warning")
        else:
            # 使用新的密码强度验证
            is_valid, password_msg = validate_password_strength(password)
            if not is_valid:
                flash(password_msg, "warning")
            else:
                # ========== 唯一性校验（手机号 → 邮箱）==========
                login_name = phone  # 使用手机号作为登录名
                try:
                    if query("SELECT id FROM users WHERE phone=?", (phone,), one=True):
                        flash(f"该手机号「{phone}」已注册，请直接登录或使用其他手机号", "warning")
                    elif query("SELECT id FROM users WHERE email=?", (email,), one=True):
                        flash(f"该邮箱「{email}」已被注册，请使用其他邮箱", "warning")
                    else:
                        if execute(
                            "INSERT INTO users(username, password, role, real_name, phone, email, max_borrow) VALUES (?,?,?,?,?,?,?)",
                            (login_name, generate_password_hash(password), "reader", nickname, phone, email,
                            int(get_setting("max_borrow_default", "5")))
                        ):
                            log_action("注册", f"新读者 {login_name}（{nickname}）")
                            flash(f"注册成功！请使用手机号「{phone}」登录，欢迎加入智慧图书馆 📚", "success")
                            return redirect(url_for("login"))
                except Exception as e:
                    logger.error(f"注册失败: {e}", exc_info=True)
                    flash(f"注册失败，请稍后重试", "danger")
    return render_template("register.html")


# ------------------ 辅助：把 sqlite3.Row 列表转成普通 dict 列表（便于 tojson） ------------------
def _rows_to_dicts(rows):
    return [dict(r) for r in rows or []]


# ------------------ 首页 / 仪表盘 ------------------
@app.route("/")
@app.route("/dashboard")
@login_required
def dashboard():
    # 统计数据 — 合并为 2 条查询（原 6 条）
    book_stats = query("""
        SELECT SUM(total_copies) total_books, COUNT(*) unique_books,
               SUM(available_copies) available_books FROM books
    """, one=True)
    user_stats = query("""
        SELECT
            (SELECT COUNT(*) FROM users WHERE role='reader') total_users,
            (SELECT COUNT(*) FROM borrows WHERE status='borrowed') borrowed_count,
            (SELECT COUNT(*) FROM borrows WHERE status='borrowed' AND due_date < date('now')) overdue_count
    """, one=True)
    stats = {
        "total_books": book_stats["total_books"] or 0,
        "unique_books": book_stats["unique_books"],
        "available_books": book_stats["available_books"] or 0,
        "total_users": user_stats["total_users"],
        "borrowed_count": user_stats["borrowed_count"],
        "overdue_count": user_stats["overdue_count"],
    }

    # 近期借还（管理员 / 馆员可见）
    recent_borrows = []
    if g.user["role"] in ("admin", "librarian"):
        recent_borrows = query("""
            SELECT b.*, u.real_name user_name, u.username user_login,
                   bk.title book_title, bk.isbn book_isbn
            FROM borrows b
            JOIN users u ON u.id = b.user_id
            JOIN books bk ON bk.id = b.book_id
            ORDER BY b.borrow_date DESC, b.id DESC LIMIT 10
        """)
    else:
        recent_borrows = query("""
            SELECT b.*, u.real_name user_name, u.username user_login,
                   bk.title book_title, bk.isbn book_isbn
            FROM borrows b
            JOIN users u ON u.id = b.user_id
            JOIN books bk ON bk.id = b.book_id
            WHERE b.user_id = ? ORDER BY b.borrow_date DESC LIMIT 10
        """, (g.user["id"],))

    # 最新公告
    announcements = query("SELECT * FROM announcements ORDER BY id DESC LIMIT 5")

    # 按分类统计
    by_category = query("""
        SELECT c.name, COUNT(b.id) cnt FROM categories c
        LEFT JOIN books b ON b.category_id = c.id
        GROUP BY c.id ORDER BY cnt DESC
    """)

    # 新书推荐（最近入库）
    new_books = query("""
        SELECT b.*, c.name category_name FROM books b
        LEFT JOIN categories c ON c.id = b.category_id
        ORDER BY b.id DESC LIMIT 6
    """)

    # 读者视角：借阅到期提醒 + 个性化推荐
    upcoming_due = []
    overdue = []
    recommendations = []
    if g.user["role"] == "reader":
        upcoming_due = query("""
            SELECT br.*, bk.title book_title,
                   CAST((julianday(br.due_date) - julianday('now')) AS INTEGER) days_left
            FROM borrows br JOIN books bk ON bk.id = br.book_id
            WHERE br.user_id = ? AND br.status = 'borrowed'
              AND br.due_date >= date('now')
              AND br.due_date <= date('now', '+7 days')
            ORDER BY br.due_date ASC
        """, (g.user["id"],))
        overdue = query("""
            SELECT br.*, bk.title book_title,
                   CAST((julianday('now') - julianday(br.due_date)) AS INTEGER) days_overdue
            FROM borrows br JOIN books bk ON bk.id = br.book_id
            WHERE br.user_id = ? AND br.status = 'borrowed' AND br.due_date < date('now')
            ORDER BY br.due_date ASC
        """, (g.user["id"],))
        # 个性化推荐
        recommendations = get_personal_recommendations(g.user["id"], 6)

    # 可视化数据（管理员视角）
    trend_data = []
    category_chart_data = []
    if g.user["role"] in ("admin", "librarian"):
        trend_data = query("""
            SELECT substr(borrow_date, 1, 7) month, COUNT(*) cnt
            FROM borrows GROUP BY month ORDER BY month DESC LIMIT 12
        """)
        trend_data = list(reversed(_rows_to_dicts(trend_data)))
        category_chart_data = query("""
            SELECT c.name label, COUNT(b.id) value
            FROM categories c LEFT JOIN books b ON b.category_id = c.id
            GROUP BY c.id ORDER BY value DESC LIMIT 8
        """)
        category_chart_data = _rows_to_dicts(category_chart_data)

    return render_template(
        "dashboard.html",
        stats=stats, recent_borrows=recent_borrows,
        announcements=announcements, by_category=by_category,
        new_books=new_books, upcoming_due=upcoming_due, overdue=overdue,
        recommendations=recommendations, trend_data=trend_data,
        category_chart_data=category_chart_data,
    )


# ------------------ 图书管理 ------------------
@app.route("/books")
@login_required
def book_list():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    location = request.args.get("location", "").strip()
    available_only = request.args.get("available", "") == "1"
    sort = request.args.get("sort", "new")  # new / popular / rating

    sql = """
        SELECT b.*, c.name category_name,
               IFNULL((SELECT AVG(score) FROM ratings WHERE book_id = b.id), 0) avg_score,
               IFNULL((SELECT COUNT(*) FROM borrows WHERE book_id = b.id), 0) borrow_count
        FROM books b
        LEFT JOIN categories c ON c.id = b.category_id WHERE 1=1
    """
    params = []
    if q:
        sql += " AND (b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like]
    if category and category.isdigit():
        sql += " AND b.category_id = ?"
        params.append(int(category))
    if location:
        sql += " AND b.location LIKE ?"
        params.append(f"%{location}%")
    if available_only:
        sql += " AND b.available_copies > 0"

    if sort == "popular":
        sql += " ORDER BY borrow_count DESC, b.id DESC"
    elif sort == "rating":
        sql += " ORDER BY avg_score DESC, b.id DESC"
    else:
        sql += " ORDER BY b.id DESC"

    books, page, total_pages, total_count = paginate(sql, params)
    categories = get_cached_categories()  # 使用缓存
    locations = query("SELECT DISTINCT location FROM books WHERE location IS NOT NULL AND location != ''")
    return render_template("books/list.html", books=books, q=q, categories=categories,
                           selected_category=category, available_only=available_only,
                           location=location, locations=locations, sort=sort,
                           page=page, total_pages=total_pages, total_count=total_count)


@app.route("/books/<int:book_id>")
@login_required
def book_detail(book_id):
    book = query("""
        SELECT b.*, c.name category_name,
               IFNULL((SELECT AVG(score) FROM ratings WHERE book_id = b.id), 0) avg_score,
               (SELECT COUNT(*) FROM ratings WHERE book_id = b.id) rating_count
        FROM books b
        LEFT JOIN categories c ON c.id = b.category_id WHERE b.id=?
    """, (book_id,), one=True)
    if not book:
        abort(404)
    # 该图书当前借阅情况
    borrows = query("""
        SELECT br.*, u.real_name user_name FROM borrows br
        JOIN users u ON u.id = br.user_id
        WHERE br.book_id=? AND br.status IN ('borrowed','overdue')
        ORDER BY br.due_date ASC
    """, (book_id,))
    # 预约情况
    reservations = query("""
        SELECT r.*, u.real_name user_name FROM reservations r
        JOIN users u ON u.id = r.user_id
        WHERE r.book_id=? AND r.status='pending'
        ORDER BY r.reserve_date ASC
    """, (book_id,))
    # 评论列表
    comments = query("""
        SELECT c.*, u.username user_name, u.real_name real_name,
               (SELECT score FROM ratings WHERE user_id=c.user_id AND book_id=c.book_id) user_score
        FROM comments c JOIN users u ON u.id = c.user_id
        WHERE c.book_id=? ORDER BY c.id DESC
    """, (book_id,))
    # 同类推荐
    related = query("""
        SELECT b.*, c.name category_name FROM books b
        LEFT JOIN categories c ON c.id = b.category_id
        WHERE b.id != ? AND b.category_id = ?
        ORDER BY b.id DESC LIMIT 4
    """, (book_id, book["category_id"] or 0))
    # 当前用户是否已收藏 / 已评分
    is_favorited = False
    my_score = None
    if g.user:
        f = query("SELECT id FROM favorites WHERE user_id=? AND book_id=?",
                  (g.user["id"], book_id), one=True)
        is_favorited = bool(f)
        r = query("SELECT score FROM ratings WHERE user_id=? AND book_id=?",
                  (g.user["id"], book_id), one=True)
        my_score = r["score"] if r else None
    return render_template("books/detail.html", book=book, borrows=borrows,
                           reservations=reservations, comments=comments,
                           related=related, is_favorited=is_favorited,
                           my_score=my_score)


@app.route("/books/new", methods=["GET", "POST"])
@staff_required
@csrf_protected
def book_new():
    categories = query("SELECT * FROM categories ORDER BY name")
    if request.method == "POST":
        data = request.form
        try:
            cover_path = save_upload("cover")
            execute("""
                INSERT INTO books(isbn, title, author, publisher, publish_year,
                category_id, location, total_copies, available_copies, description, cover)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (
                data.get("isbn", "").strip() or None,
                data["title"].strip(),
                data.get("author", "").strip(),
                data.get("publisher", "").strip(),
                int(data.get("publish_year") or 0) or None,
                int(data.get("category_id") or 0) or None,
                data.get("location", "").strip(),
                int(data.get("total_copies", 1)),
                int(data.get("total_copies", 1)),
                data.get("description", "").strip(),
                cover_path,
            ))
            log_action("新增图书", data["title"])
            flash("图书添加成功", "success")
            return redirect(url_for("book_list"))
        except Exception as e:
            flash(f"添加失败：{e}", "danger")
    return render_template("books/edit.html", book=None, categories=categories)


@app.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
@staff_required
@csrf_protected
def book_edit(book_id):
    book = query("SELECT * FROM books WHERE id=?", (book_id,), one=True)
    if not book:
        abort(404)
    categories = query("SELECT * FROM categories ORDER BY name")
    if request.method == "POST":
        data = request.form
        try:
            # 处理封面上传
            new_cover = save_upload("cover")
            remove_cover = data.get("remove_cover") == "1"
            cover_value = book["cover"]  # 默认保持原值
            if new_cover:
                cover_value = new_cover
            elif remove_cover:
                cover_value = None

            # 计算新的 available_copies（不能小于当前已借出数量）
            new_total = int(data.get("total_copies", 1))
            if new_total < 1:
                new_total = 1
            # 当前已借出数量
            borrowed = query(
                "SELECT COUNT(*) c FROM borrows WHERE book_id=? AND status='borrowed'",
                (book_id,), one=True
            )["c"]
            new_available = new_total - borrowed
            if new_available < 0:
                new_available = 0

            execute("""
                UPDATE books SET isbn=?, title=?, author=?, publisher=?,
                publish_year=?, category_id=?, location=?, total_copies=?,
                available_copies=?, description=?, cover=? WHERE id=?
            """, (
                data.get("isbn", "").strip() or None,
                data["title"].strip(),
                data.get("author", "").strip(),
                data.get("publisher", "").strip(),
                int(data.get("publish_year") or 0) or None,
                int(data.get("category_id") or 0) or None,
                data.get("location", "").strip(),
                new_total,
                new_available,
                data.get("description", "").strip(),
                cover_value,
                book_id,
            ))
            log_action("编辑图书", data["title"])
            flash("图书信息更新成功", "success")
            return redirect(url_for("book_detail", book_id=book_id))
        except Exception as e:
            flash(f"保存失败：{e}", "danger")
    return render_template("books/edit.html", book=book, categories=categories)


@app.route("/books/<int:book_id>/delete", methods=["POST"])
@admin_required
@csrf_protected
def book_delete(book_id):
    pending = query("SELECT COUNT(*) c FROM borrows WHERE book_id=? AND status='borrowed'",
                    (book_id,), one=True)["c"]
    if pending:
        flash("该书仍有未归还的借阅记录，无法删除", "warning")
        return redirect(url_for("book_detail", book_id=book_id))
    execute("DELETE FROM books WHERE id=?", (book_id,))
    log_action("删除图书", f"book_id={book_id}")
    flash("图书已删除", "success")
    return redirect(url_for("book_list"))


# ------------------ 借阅管理 ------------------
@app.route("/borrows", methods=["GET", "POST"])
@staff_required
@csrf_protected
def borrow_manage():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "borrow":
            user_id = int(request.form["user_id"])
            book_id = int(request.form["book_id"])
            return do_borrow(user_id, book_id)
        if action == "return":
            borrow_id = int(request.form["borrow_id"])
            return do_return(borrow_id)

    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    sql = """
        SELECT b.*, u.real_name user_name, u.username user_login,
               bk.title book_title, bk.isbn book_isbn
        FROM borrows b
        JOIN users u ON u.id = b.user_id
        JOIN books bk ON bk.id = b.book_id WHERE 1=1
    """
    params = []
    if q:
        sql += " AND (bk.title LIKE ? OR u.real_name LIKE ? OR u.username LIKE ? OR bk.isbn LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like, like]
    if status:
        sql += " AND b.status = ?"
        params.append(status)
    sql += " ORDER BY CASE WHEN b.status='borrowed' THEN 0 ELSE 1 END, b.due_date ASC, b.id DESC"
    borrows, page, total_pages, total_count = paginate(sql, params, per_page=50)
    users = query("SELECT id, username, real_name FROM users WHERE role='reader' AND status='active' ORDER BY username")
    books = query("SELECT id, title, isbn, available_copies FROM books WHERE available_copies>0 ORDER BY title")
    return render_template("borrows/list.html", borrows=borrows, users=users,
                           books=books, q=q, status=status,
                           page=page, total_pages=total_pages, total_count=total_count)


def do_borrow(user_id, book_id):
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    book = query("SELECT * FROM books WHERE id=?", (book_id,), one=True)
    if not user or not book:
        flash("读者或图书不存在", "danger")
        return redirect(url_for("borrow_manage"))
    if book["available_copies"] <= 0:
        flash("该书当前无可借册数", "warning")
        return redirect(url_for("borrow_manage"))
    current = query("SELECT COUNT(*) c FROM borrows WHERE user_id=? AND status='borrowed'",
                    (user_id,), one=True)["c"]
    if current >= user["max_borrow"]:
        flash(f"该读者已达最大借阅数 {user['max_borrow']} 册", "warning")
        return redirect(url_for("borrow_manage"))

    borrow_days = int(get_setting("borrow_days", "30"))
    now = datetime.now()
    due = (now + timedelta(days=borrow_days)).strftime("%Y-%m-%d")
    execute("""
        INSERT INTO borrows(user_id, book_id, borrow_date, due_date, operator_id, status)
        VALUES (?,?,?,?,?,?)
    """, (user_id, book_id, now.strftime("%Y-%m-%d"), due, g.user["id"], "borrowed"))
    execute("UPDATE books SET available_copies = available_copies - 1 WHERE id=?", (book_id,))
    # 自动完成该读者对该书的预约
    execute("UPDATE reservations SET status='fulfilled' WHERE user_id=? AND book_id=? AND status='pending'",
            (user_id, book_id))
    log_action("借出", f"{user['real_name']} -> {book['title']}")
    # 检查并授予成就
    check_and_award_achievements(user_id)
    flash("借出操作成功", "success")
    return redirect(url_for("borrow_manage"))


def do_return(borrow_id):
    borrow = query("SELECT b.*, bk.title book_title FROM borrows b JOIN books bk ON bk.id=b.book_id WHERE b.id=?",
                   (borrow_id,), one=True)
    if not borrow:
        flash("借阅记录不存在", "danger")
        return redirect(url_for("borrow_manage"))
    today = datetime.now().strftime("%Y-%m-%d")
    days, fine = compute_fine(borrow["due_date"])
    execute("""
        UPDATE borrows SET return_date=?, status=?, return_operator_id=?, fine=? WHERE id=?
    """, (today, "returned", g.user["id"], fine, borrow_id))
    execute("UPDATE books SET available_copies = available_copies + 1 WHERE id=?", (borrow["book_id"],))
    log_action("归还", f"{borrow['book_title']} - 罚款 {fine}")
    if fine > 0:
        flash(f"归还成功，逾期 {days} 天，罚款 ¥{fine}", "warning")
    else:
        flash("归还成功", "success")
    return redirect(url_for("borrow_manage"))


@app.route("/borrows/<int:borrow_id>/renew", methods=["POST"])
@staff_required
@csrf_protected
def borrow_renew(borrow_id):
    borrow = query("SELECT * FROM borrows WHERE id=?", (borrow_id,), one=True)
    if not borrow or borrow["status"] != "borrowed":
        flash("无法续借", "warning")
        return redirect(url_for("borrow_manage"))
    borrow_days = int(get_setting("borrow_days", "30"))
    new_due = (datetime.now() + timedelta(days=borrow_days)).strftime("%Y-%m-%d")
    execute("UPDATE borrows SET due_date=? WHERE id=?", (new_due, borrow_id))
    log_action("续借", f"borrow_id={borrow_id}")
    flash("续借成功", "success")
    return redirect(url_for("borrow_manage"))


# ------------------ 我的借阅（读者视角） ------------------
@app.route("/my-borrows")
@login_required
def my_borrows():
    borrows = query("""
        SELECT b.*, bk.title book_title, bk.isbn book_isbn
        FROM borrows b JOIN books bk ON bk.id = b.book_id
        WHERE b.user_id=? ORDER BY b.borrow_date DESC
    """, (g.user["id"],))
    reservations = query("""
        SELECT r.*, bk.title book_title, bk.isbn book_isbn
        FROM reservations r JOIN books bk ON bk.id = r.book_id
        WHERE r.user_id=? ORDER BY r.reserve_date DESC
    """, (g.user["id"],))
    return render_template("borrows/my.html", borrows=borrows, reservations=reservations,
                           compute_fine=compute_fine)


@app.route("/books/<int:book_id>/reserve", methods=["POST"])
@login_required
def book_reserve(book_id):
    book = query("SELECT * FROM books WHERE id=?", (book_id,), one=True)
    if not book:
        abort(404)
    if book["available_copies"] > 0:
        flash("该书目前可借，无需预约", "info")
        return redirect(url_for("book_detail", book_id=book_id))
    # 检查是否已预约
    exist = query("SELECT * FROM reservations WHERE user_id=? AND book_id=? AND status='pending'",
                  (g.user["id"], book_id), one=True)
    if exist:
        flash("您已对该书进行了预约", "info")
        return redirect(url_for("book_detail", book_id=book_id))
    today = datetime.now()
    expire = (today + timedelta(days=7)).strftime("%Y-%m-%d")
    execute("""INSERT INTO reservations(user_id, book_id, reserve_date, expire_date, status)
               VALUES (?,?,?,?,?)""",
            (g.user["id"], book_id, today.strftime("%Y-%m-%d"), expire, "pending"))
    log_action("预约图书", book["title"])
    flash("预约成功，图书到馆后请尽快取书", "success")
    return redirect(url_for("book_detail", book_id=book_id))


@app.route("/reservations/<int:reserve_id>/cancel", methods=["POST"])
@login_required
def reserve_cancel(reserve_id):
    reserve = query("SELECT * FROM reservations WHERE id=?", (reserve_id,), one=True)
    if not reserve:
        abort(404)
    if g.user["role"] not in ("admin", "librarian") and reserve["user_id"] != g.user["id"]:
        abort(403)
    execute("UPDATE reservations SET status='cancelled' WHERE id=?", (reserve_id,))
    flash("预约已取消", "info")
    return redirect(request.referrer or url_for("my_borrows"))


# ------------------ 收藏 / 书架 ------------------
@app.route("/books/<int:book_id>/favorite", methods=["POST"])
@login_required
def book_favorite(book_id):
    book = query("SELECT id FROM books WHERE id=?", (book_id,), one=True)
    if not book:
        abort(404)
    exist = query("SELECT id FROM favorites WHERE user_id=? AND book_id=?",
                  (g.user["id"], book_id), one=True)
    if exist:
        execute("DELETE FROM favorites WHERE id=?", (exist["id"],))
        flash("已从书架中移除", "info")
    else:
        execute("INSERT INTO favorites(user_id, book_id) VALUES(?,?)",
                (g.user["id"], book_id))
        flash("已加入我的书架", "success")
        check_and_award_achievements(g.user["id"])
    log_action("收藏", f"book_id={book_id}")
    return redirect(request.referrer or url_for("book_detail", book_id=book_id))


@app.route("/favorites")
@login_required
def my_favorites():
    books = query("""
        SELECT b.*, c.name category_name,
               IFNULL((SELECT AVG(score) FROM ratings WHERE book_id = b.id), 0) avg_score,
               f.created_at added_at
        FROM favorites f JOIN books b ON b.id = f.book_id
        LEFT JOIN categories c ON c.id = b.category_id
        WHERE f.user_id=? ORDER BY f.id DESC
    """, (g.user["id"],))
    return render_template("favorites.html", books=books)


# ------------------ 评分与评论 ------------------
@app.route("/books/<int:book_id>/rate", methods=["POST"])
@login_required
def book_rate(book_id):
    score = int(request.form.get("score", 0))
    if score < 1 or score > 5:
        flash("评分必须在 1-5 分之间", "warning")
        return redirect(request.referrer or url_for("book_detail", book_id=book_id))
    # 替换或插入
    exist = query("SELECT id FROM ratings WHERE user_id=? AND book_id=?",
                  (g.user["id"], book_id), one=True)
    if exist:
        execute("UPDATE ratings SET score=? WHERE id=?", (score, exist["id"]))
    else:
        execute("INSERT INTO ratings(user_id, book_id, score) VALUES(?,?,?)",
                (g.user["id"], book_id, score))
    check_and_award_achievements(g.user["id"])
    flash("评分已保存", "success")
    return redirect(url_for("book_detail", book_id=book_id))


@app.route("/books/<int:book_id>/comment", methods=["POST"])
@login_required
def book_comment(book_id):
    content = request.form.get("content", "").strip()
    if not content:
        flash("评论内容不能为空", "warning")
        return redirect(url_for("book_detail", book_id=book_id))
    execute("INSERT INTO comments(user_id, book_id, content) VALUES(?,?,?)",
            (g.user["id"], book_id, content))
    log_action("评论", f"book_id={book_id}")
    check_and_award_achievements(g.user["id"])
    flash("评论已发布", "success")
    return redirect(url_for("book_detail", book_id=book_id))


@app.route("/comments/<int:comment_id>/delete", methods=["POST"])
@login_required
def comment_delete(comment_id):
    comment = query("SELECT * FROM comments WHERE id=?", (comment_id,), one=True)
    if not comment:
        abort(404)
    if comment["user_id"] != g.user["id"] and g.user["role"] not in ("admin", "librarian"):
        abort(403)
    execute("DELETE FROM comments WHERE id=?", (comment_id,))
    flash("评论已删除", "info")
    return redirect(url_for("book_detail", book_id=comment["book_id"]))


# ------------------ 用户管理 ------------------
@app.route("/users")
@staff_required
def user_list():
    q = request.args.get("q", "").strip()
    role = request.args.get("role", "")
    sql = "SELECT * FROM users WHERE 1=1"
    params = []
    if q:
        sql += " AND (username LIKE ? OR real_name LIKE ? OR phone LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like]
    if role:
        sql += " AND role = ?"
        params.append(role)
    sql += " ORDER BY id DESC"
    users, page, total_pages, total_count = paginate(sql, params)
    return render_template("users/list.html", users=users, q=q, role=role,
                           page=page, total_pages=total_pages, total_count=total_count)


@app.route("/users/new", methods=["GET", "POST"])
@staff_required
@csrf_protected
def user_new():
    from werkzeug.security import generate_password_hash as gph
    if request.method == "POST":
        data = request.form
        try:
            execute("""
                INSERT INTO users(username, password, role, real_name, phone, email, max_borrow)
                VALUES (?,?,?,?,?,?,?)
            """, (
                data["username"].strip(),
                gph(data.get("password", "123456")),
                data.get("role", "reader"),
                data.get("real_name", "").strip(),
                data.get("phone", "").strip(),
                data.get("email", "").strip(),
                int(data.get("max_borrow", 5)),
            ))
            log_action("新增用户", data["username"])
            flash("用户创建成功", "success")
            return redirect(url_for("user_list"))
        except Exception as e:
            flash(f"创建失败：{e}", "danger")
    return render_template("users/edit.html", user=None)


@app.route("/users/<int:user_id>")
@staff_required
def user_detail(user_id):
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if not user:
        abort(404)
    borrows = query("""
        SELECT b.*, bk.title book_title, bk.isbn book_isbn
        FROM borrows b JOIN books bk ON bk.id=b.book_id
        WHERE b.user_id=? ORDER BY b.borrow_date DESC
    """, (user_id,))
    # 借阅统计
    stats = {
        "total_borrowed": len(borrows),
        "active_borrowed": sum(1 for b in borrows if b["status"] == "borrowed"),
        "returned_count": sum(1 for b in borrows if b["status"] == "returned"),
        "total_fine": round(sum(b["fine"] or 0 for b in borrows), 2),
    }
    return render_template("users/detail.html", user=user, borrows=borrows,
                           compute_fine=compute_fine, stats=stats)


@app.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@staff_required
@csrf_protected
def user_edit(user_id):
    from werkzeug.security import generate_password_hash as gph
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if not user:
        abort(404)
    if request.method == "POST":
        data = request.form
        parts = ["real_name=?", "phone=?", "email=?", "max_borrow=?", "status=?", "role=?"]
        values = [
            data.get("real_name", "").strip(),
            data.get("phone", "").strip(),
            data.get("email", "").strip(),
            int(data.get("max_borrow", 5)),
            data.get("status", "active"),
            data.get("role", "reader"),
        ]
        # 处理头像上传
        avatar_path = save_upload("avatar")
        if avatar_path:
            parts.append("avatar=?")
            values.append(avatar_path)
        # 是否删除头像
        if data.get("remove_avatar") == "1":
            parts.append("avatar=?")
            values.append(None)
        if data.get("password"):
            parts.append("password=?")
            values.append(gph(data["password"]))
        values.append(user_id)
        execute(f"UPDATE users SET {', '.join(parts)} WHERE id=?", values)
        log_action("编辑用户", user["username"])
        flash("用户信息已更新", "success")
        return redirect(url_for("user_detail", user_id=user_id))
    return render_template("users/edit.html", user=user)


@app.route("/users/<int:user_id>/toggle-status", methods=["POST"])
@admin_required
@csrf_protected
def user_toggle_status(user_id):
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if not user:
        abort(404)
    new_status = "frozen" if user["status"] == "active" else "active"
    execute("UPDATE users SET status=? WHERE id=?", (new_status, user_id))
    flash("用户状态已更新", "success")
    return redirect(url_for("user_detail", user_id=user_id))


@app.route("/users/<int:user_id>/reset-password", methods=["POST"])
@admin_required
@csrf_protected
def user_reset_password(user_id):
    from werkzeug.security import generate_password_hash as gph
    new_password = request.form.get("password", "").strip() or "123456"
    execute("UPDATE users SET password=? WHERE id=?", (gph(new_password), user_id))
    log_action("重置密码", f"user_id={user_id}")
    flash(f"密码已重置为 {new_password}", "success")
    return redirect(url_for("user_detail", user_id=user_id))


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
@csrf_protected
def user_delete(user_id):
    if user_id == g.user["id"]:
        flash("不能删除自己的账号", "warning")
        return redirect(url_for("user_list"))
    target = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if not target:
        abort(404)
    # 校验：有未归还借阅记录时禁止删除
    active_borrows = query(
        "SELECT COUNT(*) c FROM borrows WHERE user_id=? AND status='borrowed'",
        (user_id,), one=True
    )["c"]
    if active_borrows > 0:
        flash(f"该用户仍有 {active_borrows} 册图书未归还，请先处理借阅后再删除", "warning")
        return redirect(url_for("user_detail", user_id=user_id))
    # 级联删除所有关联数据
    execute("DELETE FROM borrows WHERE user_id=?", (user_id,))
    execute("DELETE FROM favorites WHERE user_id=?", (user_id,))
    execute("DELETE FROM ratings WHERE user_id=?", (user_id,))
    execute("DELETE FROM comments WHERE user_id=?", (user_id,))
    execute("DELETE FROM wishlists WHERE user_id=?", (user_id,))
    execute("DELETE FROM achievements WHERE user_id=?", (user_id,))
    execute("DELETE FROM fine_payments WHERE user_id=?", (user_id,))
    execute("DELETE FROM reservations WHERE user_id=?", (user_id,))
    execute("DELETE FROM password_reset_tokens WHERE user_id=?", (user_id,))
    execute("DELETE FROM operation_logs WHERE user_id=?", (user_id,))
    # 删除 announcements 的作者关联（同时删除其发布的公告）
    execute("DELETE FROM announcements WHERE author_id=?", (user_id,))
    # 最后删除用户
    execute("DELETE FROM users WHERE id=?", (user_id,))
    log_action("删除用户", f"user={target['username']}")
    flash(f"已删除用户「{target['username']}」及相关数据", "info")
    return redirect(url_for("user_list"))


@app.route("/profile/deactivate", methods=["POST"])
@login_required
@csrf_protected
def profile_deactivate():
    uid = g.user["id"]
    username = g.user["username"]
    # 校验：有未归还借阅记录时禁止注销
    active_borrows = query(
        "SELECT COUNT(*) c FROM borrows WHERE user_id=? AND status='borrowed'",
        (uid,), one=True
    )["c"]
    if active_borrows > 0:
        flash(f"您还有 {active_borrows} 册图书未归还，请先归还后再申请注销", "warning")
        return redirect(url_for("profile"))
    # 软删除：标记为 deactivated
    execute("UPDATE users SET status='deactivated' WHERE id=?", (uid,))
    log_action("注销账号", f"user={username}")
    session.clear()
    flash("您的账号已注销，感谢您的使用 👋", "info")
    return redirect(url_for("login"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
@csrf_protected
def profile():
    from werkzeug.security import generate_password_hash as gph
    if request.method == "POST":
        data = request.form
        parts = ["real_name=?", "phone=?", "email=?"]
        values = [
            data.get("real_name", "").strip(),
            data.get("phone", "").strip(),
            data.get("email", "").strip(),
        ]
        if data.get("password"):
            if data["password"] != data.get("password2"):
                flash("两次输入的密码不一致", "warning")
                return redirect(url_for("profile"))
            parts.append("password=?")
            values.append(gph(data["password"]))
            flash("密码已修改", "success")
        # 处理头像
        avatar_path = save_upload("avatar")
        if avatar_path:
            parts.append("avatar=?")
            values.append(avatar_path)
        if data.get("remove_avatar") == "1":
            parts.append("avatar=?")
            values.append(None)
        values.append(g.user["id"])
        execute(f"UPDATE users SET {', '.join(parts)} WHERE id=?", values)
        flash("个人资料已更新", "success")
        return redirect(url_for("profile"))
    return render_template("profile.html")


# ------------------ 分类管理 ------------------
@app.route("/categories", methods=["GET", "POST"])
@staff_required
@csrf_protected
def category_list():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            name = sanitize_input(request.form.get("name", "").strip())
            desc = sanitize_input(request.form.get("description", "").strip())
            if name:
                if execute("INSERT INTO categories(name, description) VALUES (?,?)", (name, desc)):
                    invalidate_category_cache()  # 使缓存失效
                    flash("分类添加成功", "success")
        elif action == "delete":
            cid = safe_int(request.form.get("id", 0))
            cnt = query("SELECT COUNT(*) c FROM books WHERE category_id=?", (cid,), one=True)["c"]
            if cnt > 0:
                flash("该分类下仍有图书，无法删除", "warning")
            else:
                if execute("DELETE FROM categories WHERE id=?", (cid,)):
                    invalidate_category_cache()  # 使缓存失效
                    flash("分类已删除", "info")
        return redirect(url_for("category_list"))
    categories = query("""
        SELECT c.*, COUNT(b.id) book_count FROM categories c
        LEFT JOIN books b ON b.category_id=c.id GROUP BY c.id ORDER BY c.name
    """)
    return render_template("categories.html", categories=categories)


# ------------------ 公告管理 ------------------
@app.route("/announcements", methods=["GET", "POST"])
@staff_required
@csrf_protected
def announcements():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        if title:
            execute("INSERT INTO announcements(title, content, author_id) VALUES (?,?,?)",
                    (title, content, g.user["id"]))
            flash("公告已发布", "success")
        return redirect(url_for("announcements"))
    items = query("SELECT a.*, u.real_name author_name FROM announcements a "
                  "LEFT JOIN users u ON u.id=a.author_id ORDER BY a.id DESC")
    return render_template("announcements.html", items=items)


@app.route("/announcements/<int:aid>/delete", methods=["POST"])
@staff_required
@csrf_protected
def announcement_delete(aid):
    execute("DELETE FROM announcements WHERE id=?", (aid,))
    return redirect(url_for("announcements"))


# ------------------ 统计报表 ------------------
@app.route("/reports")
@staff_required
def reports():
    # 热门借阅排行
    popular = query("""
        SELECT bk.id, bk.title, bk.author, COUNT(br.id) borrow_count
        FROM books bk LEFT JOIN borrows br ON br.book_id = bk.id
        GROUP BY bk.id ORDER BY borrow_count DESC LIMIT 10
    """)
    # 逾期读者排行
    overdue_users = query("""
        SELECT u.id, u.username, u.real_name, COUNT(*) overdue_count,
               SUM(CASE WHEN br.fine > 0 THEN br.fine ELSE 0 END) total_fine
        FROM users u JOIN borrows br ON br.user_id=u.id
        WHERE br.status='returned' AND br.fine>0
        GROUP BY u.id ORDER BY overdue_count DESC LIMIT 10
    """)
    # 按月借阅趋势
    trend = query("""
        SELECT substr(borrow_date, 1, 7) month, COUNT(*) cnt
        FROM borrows GROUP BY month ORDER BY month DESC LIMIT 12
    """)
    trend = list(reversed(trend))
    return render_template("reports.html", popular=popular,
                           overdue_users=overdue_users, trend=trend)


# ------------------ 系统日志 ------------------
@app.route("/logs")
@admin_required
def operation_logs():
    sql = """
        SELECT l.*, u.username user_name FROM operation_logs l
        LEFT JOIN users u ON u.id=l.user_id
        ORDER BY l.id DESC
    """
    logs, page, total_pages, total_count = paginate(sql, per_page=50)
    return render_template("logs.html", logs=logs,
                           page=page, total_pages=total_pages, total_count=total_count)


# ------------------ 系统设置 ------------------
@app.route("/settings", methods=["GET", "POST"])
@admin_required
@csrf_protected
def settings():
    if request.method == "POST":
        for key in ("library_name", "borrow_days", "renew_times",
                    "fine_per_day", "max_borrow_default"):
            value = request.form.get(key, "")
            execute("INSERT INTO settings(key, value) VALUES(?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, value))
        flash("设置已保存", "success")
        return redirect(url_for("settings"))
    settings = {}
    for row in query("SELECT * FROM settings"):
        settings[row["key"]] = row["value"]
    return render_template("settings.html", settings=settings)


# ------------------ 阅读成就系统辅助 ------------------
ACHIEVEMENT_DEFS = {
    "first_borrow": {"name": "初出茅庐", "desc": "完成第一次借阅", "icon": "📘", "req": 1},
    "borrow_5": {"name": "勤学好读", "desc": "累计借阅 5 本图书", "icon": "📚", "req": 5},
    "borrow_10": {"name": "书香门第", "desc": "累计借阅 10 本图书", "icon": "🏛️", "req": 10},
    "borrow_25": {"name": "博览群书", "desc": "累计借阅 25 本图书", "icon": "🎓", "req": 25},
    "borrow_50": {"name": "图书馆常客", "desc": "累计借阅 50 本图书", "icon": "👑", "req": 50},
    "first_comment": {"name": "乐于分享", "desc": "发表第一条评论", "icon": "💬", "req": 1},
    "first_rating": {"name": "鉴赏家", "desc": "完成第一次评分", "icon": "⭐", "req": 1},
    "first_favorite": {"name": "收藏家", "desc": "收藏第一本图书", "icon": "❤️", "req": 1},
}


def check_and_award_achievements(user_id):
    """检查并授予读者成就徽章"""
    total_borrows = query("SELECT COUNT(*) c FROM borrows WHERE user_id=?", (user_id,), one=True)["c"]
    total_comments = query("SELECT COUNT(*) c FROM comments WHERE user_id=?", (user_id,), one=True)["c"]
    total_ratings = query("SELECT COUNT(*) c FROM ratings WHERE user_id=?", (user_id,), one=True)["c"]
    total_favs = query("SELECT COUNT(*) c FROM favorites WHERE user_id=?", (user_id,), one=True)["c"]

    checks = [
        ("first_borrow", total_borrows >= 1, f"第 {total_borrows} 次借阅"),
        ("borrow_5", total_borrows >= 5, f"累计 {total_borrows} 本"),
        ("borrow_10", total_borrows >= 10, f"累计 {total_borrows} 本"),
        ("borrow_25", total_borrows >= 25, f"累计 {total_borrows} 本"),
        ("borrow_50", total_borrows >= 50, f"累计 {total_borrows} 本"),
        ("first_comment", total_comments >= 1, f"第 {total_comments} 条评论"),
        ("first_rating", total_ratings >= 1, f"第 {total_ratings} 次评分"),
        ("first_favorite", total_favs >= 1, f"第 {total_favs} 次收藏"),
    ]
    earned = []
    for atype, condition, detail in checks:
        if not condition:
            continue
        exist = query("SELECT id FROM achievements WHERE user_id=? AND achievement_type=?",
                      (user_id, atype), one=True)
        if not exist:
            execute("INSERT INTO achievements(user_id, achievement_type, detail) VALUES(?,?,?)",
                    (user_id, atype, detail))
            earned.append(ACHIEVEMENT_DEFS[atype]["name"])
    return earned


def get_user_achievements(user_id):
    """获取用户已得成就列表"""
    rows = query("SELECT * FROM achievements WHERE user_id=? ORDER BY earned_at DESC", (user_id,))
    return rows


# ------------------ 罚款管理 ------------------
@app.route("/fines")
@staff_required
def fine_manage():
    """未缴罚款总览"""
    q = request.args.get("q", "").strip()
    sql = """
        SELECT u.id user_id, u.username, u.real_name, u.phone,
               COUNT(CASE WHEN b.status='borrowed' AND b.due_date < date('now') THEN 1 END) overdue_count,
               SUM(CASE WHEN b.status='returned' AND b.fine>0 THEN b.fine ELSE 0 END) returned_fine,
               SUM(CASE WHEN b.status='borrowed' AND b.due_date < date('now')
                   THEN CAST((julianday('now') - julianday(b.due_date)) AS INTEGER) * ?
                   ELSE 0 END) pending_fine
        FROM users u LEFT JOIN borrows b ON b.user_id = u.id
        WHERE u.role = 'reader'
    """
    params = [get_fine_per_day()]
    if q:
        sql += " AND (u.username LIKE ? OR u.real_name LIKE ? OR u.phone LIKE ?)"
        like = f"%{q}%"
        params += [like, like, like]
    sql += " GROUP BY u.id HAVING overdue_count > 0 OR returned_fine > 0 OR pending_fine > 0 ORDER BY u.id DESC"
    users = query(sql, params)

    unpaid_borrows = query("""
        SELECT b.*, u.real_name user_name, u.username user_login,
               bk.title book_title, bk.isbn book_isbn
        FROM borrows b JOIN users u ON u.id=b.user_id JOIN books bk ON bk.id=b.book_id
        WHERE b.status='borrowed' AND b.due_date < date('now')
        ORDER BY b.due_date ASC
    """)
    return render_template("fines/list.html", users=users, unpaid_borrows=unpaid_borrows,
                           compute_fine=compute_fine, q=q)


@app.route("/fines/<int:borrow_id>/pay", methods=["POST"])
@staff_required
@csrf_protected
def fine_pay(borrow_id):
    """标记罚款已缴清"""
    borrow = query("SELECT * FROM borrows WHERE id=?", (borrow_id,), one=True)
    if not borrow:
        abort(404)
    _, fine_amount = compute_fine(borrow["due_date"])
    if fine_amount <= 0:
        flash("该借阅无逾期罚款", "info")
        return redirect(url_for("fine_manage"))
    note = request.form.get("note", "").strip()
    execute("""INSERT INTO fine_payments(user_id, borrow_id, amount, operator_id, note)
               VALUES(?,?,?,?,?)""",
            (borrow["user_id"], borrow_id, fine_amount, g.user["id"], note))
    # 标记该笔罚款已结清：把 borrow 的 fine 字段标记（已有 fine 即视为已计算，pay 记入 payment 表）
    log_action("收取罚款", f"user_id={borrow['user_id']}, amount=¥{fine_amount}")
    flash(f"已收罚款 ¥{fine_amount:.2f}", "success")
    return redirect(url_for("fine_manage"))


@app.route("/my-fines")
@login_required
def my_fines():
    """读者视角：我的罚款"""
    borrows = query("""
        SELECT b.*, bk.title book_title, bk.isbn book_isbn
        FROM borrows b JOIN books bk ON bk.id=b.book_id WHERE b.user_id=?
        ORDER BY b.borrow_date DESC
    """, (g.user["id"],))
    payments = query("SELECT * FROM fine_payments WHERE user_id=? ORDER BY payment_date DESC",
                      (g.user["id"],))
    total_unpaid = sum(max(compute_fine(b["due_date"])[1], 0) for b in borrows
                        if b["status"] == "borrowed")
    total_paid = sum(p["amount"] or 0 for p in payments)
    return render_template("fines/my.html", borrows=borrows, payments=payments,
                           compute_fine=compute_fine, total_unpaid=total_unpaid, total_paid=total_paid)


# ------------------ 图书推荐引擎 ------------------
def get_personal_recommendations(user_id, limit=6):
    """基于用户的借阅历史和分类偏好推荐图书"""
    # 获取用户常读分类
    category_prefs = query("""
        SELECT b.category_id, COUNT(*) cnt FROM borrows br
        JOIN books b ON b.id = br.book_id
        WHERE br.user_id = ? AND b.category_id IS NOT NULL
        GROUP BY b.category_id ORDER BY cnt DESC LIMIT 3
    """, (user_id,))

    borrowed_ids = set(b["id"] for b in query(
        "SELECT DISTINCT book_id id FROM borrows WHERE user_id=?", (user_id,)))
    fav_ids = set(b["id"] for b in query(
        "SELECT DISTINCT book_id id FROM favorites WHERE user_id=?", (user_id,)))
    excluded_ids = borrowed_ids | fav_ids | {0}

    recommended = []
    if category_prefs:
        for pref in category_prefs:
            placeholders = ",".join("?" * len(excluded_ids))
            recs = query(f"""
                SELECT b.*, c.name category_name,
                       IFNULL((SELECT AVG(score) FROM ratings WHERE book_id = b.id), 0) avg_score
                FROM books b LEFT JOIN categories c ON c.id = b.category_id
                WHERE b.category_id = ? AND b.id NOT IN ({placeholders})
                ORDER BY b.id DESC LIMIT ?
            """, [pref["category_id"]] + list(excluded_ids) + [max(2, limit // len(category_prefs))])
            recommended.extend(recs)
            # 更新排除列表避免重复
            for r in recs:
                excluded_ids.add(r["id"])

    # 补全：若推荐不足则按热门补齐
    if len(recommended) < limit:
        placeholders = ",".join("?" * len(excluded_ids))
        remaining = limit - len(recommended)
        hot = query(f"""
            SELECT b.*, c.name category_name,
                   IFNULL((SELECT AVG(score) FROM ratings WHERE book_id = b.id), 0) avg_score,
                   (SELECT COUNT(*) FROM borrows WHERE book_id = b.id) borrow_count
            FROM books b LEFT JOIN categories c ON c.id = b.category_id
            WHERE b.id NOT IN ({placeholders})
            ORDER BY borrow_count DESC, b.id DESC LIMIT ?
        """, list(excluded_ids) + [remaining])
        recommended.extend(hot)

    seen = set()
    unique = []
    for r in recommended:
        if r["id"] not in seen:
            seen.add(r["id"])
            unique.append(r)
    return unique[:limit]


# ------------------ 图书批量导入 ------------------
@app.route("/books/import", methods=["GET", "POST"])
@staff_required
@csrf_protected
def book_import():
    if request.method == "POST":
        f = request.files.get("csv_file")
        if not f or not f.filename:
            flash("请选择 CSV 文件", "warning")
            return redirect(url_for("book_import"))
        try:
            content = f.read().decode("utf-8-sig")
        except Exception:
            flash("文件编码错误，请使用 UTF-8 编码", "danger")
            return redirect(url_for("book_import"))

        lines = content.strip().splitlines()
        if len(lines) < 2:
            flash("文件内容为空或格式不正确", "warning")
            return redirect(url_for("book_import"))

        reader = csv.reader(lines)
        header = [h.strip() for h in next(reader)]
        # 处理可选列：isbn, title, author, publisher, publish_year, category, location, total_copies, description
        idx = {name: i for i, name in enumerate(header)}

        success = 0
        skipped = 0
        categories_map = {c["name"]: c["id"] for c in query("SELECT * FROM categories")}
        for row in reader:
            if not any(row):
                continue
            title = (row[idx["title"]] if "title" in idx else "").strip()
            if not title:
                skipped += 1
                continue
            isbn = (row[idx["isbn"]] if "isbn" in idx else "").strip() or None
            author = (row[idx["author"]] if "author" in idx else "").strip()
            publisher = (row[idx["publisher"]] if "publisher" in idx else "").strip()
            try:
                year = int(row[idx["publish_year"]]) if "publish_year" in idx and row[idx["publish_year"]].strip() else None
            except Exception:
                year = None
            cat_name = (row[idx["category"]] if "category" in idx else "").strip()
            category_id = categories_map.get(cat_name) if cat_name else None
            # 若分类不存在则自动创建
            if cat_name and category_id is None:
                execute("INSERT INTO categories(name) VALUES(?)", (cat_name,))
                new_cat = query("SELECT id FROM categories WHERE name=?", (cat_name,), one=True)
                category_id = new_cat["id"]
                categories_map[cat_name] = category_id
            location = (row[idx["location"]] if "location" in idx else "").strip()
            try:
                total = int(row[idx["total_copies"]]) if "total_copies" in idx and row[idx["total_copies"]].strip() else 1
            except Exception:
                total = 1
            description = (row[idx["description"]] if "description" in idx else "").strip()
            try:
                execute("""
                    INSERT INTO books(isbn, title, author, publisher, publish_year,
                    category_id, location, total_copies, available_copies, description)
                    VALUES(?,?,?,?,?,?,?,?,?,?)
                """, (isbn, title, author, publisher, year, category_id, location,
                      total, total, description))
                success += 1
            except Exception:
                skipped += 1
        log_action("批量导入图书", f"成功 {success} 条，跳过 {skipped} 条")
        flash(f"导入完成：成功 {success} 条，跳过 {skipped} 条", "success")
        return redirect(url_for("book_list"))
    return render_template("books/import.html")


# ------------------ 心愿单 / 图书求购 ------------------
@app.route("/wishlist", methods=["GET", "POST"])
@login_required
@csrf_protected
def wishlist():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("书名不能为空", "warning")
        else:
            author = request.form.get("author", "").strip()
            isbn = request.form.get("isbn", "").strip()
            reason = request.form.get("reason", "").strip()
            execute("INSERT INTO wishlists(user_id, title, author, isbn, reason) VALUES(?,?,?,?,?)",
                    (g.user["id"], title, author, isbn, reason))
            log_action("添加心愿单", title)
            flash("已提交到心愿单", "success")
        return redirect(url_for("wishlist"))
    items = query("""
        SELECT w.*, u.username user_name, u.real_name real_name
        FROM wishlists w LEFT JOIN users u ON u.id = w.user_id
        WHERE w.user_id = ? ORDER BY w.id DESC
    """, (g.user["id"],)) if g.user["role"] == "reader" else query("""
        SELECT w.*, u.username user_name, u.real_name real_name
        FROM wishlists w LEFT JOIN users u ON u.id = w.user_id
        ORDER BY w.id DESC
    """)
    return render_template("wishlist.html", items=items)


@app.route("/wishlist/<int:wid>/status", methods=["POST"])
@staff_required
@csrf_protected
def wishlist_status(wid):
    status = request.form.get("status", "pending")
    note = request.form.get("note", "").strip()
    execute("UPDATE wishlists SET status=?, note=? WHERE id=?", (status, note, wid))
    log_action("处理心愿单", f"wid={wid}, status={status}")
    flash("心愿单状态已更新", "success")
    return redirect(url_for("wishlist"))


@app.route("/wishlist/<int:wid>/delete", methods=["POST"])
@login_required
@csrf_protected
def wishlist_delete(wid):
    item = query("SELECT * FROM wishlists WHERE id=?", (wid,), one=True)
    if not item:
        abort(404)
    if g.user["role"] not in ("admin", "librarian") and item["user_id"] != g.user["id"]:
        abort(403)
    execute("DELETE FROM wishlists WHERE id=?", (wid,))
    flash("已从心愿单中移除", "info")
    return redirect(url_for("wishlist"))


# ------------------ 阅读成就 & 排行榜 ------------------
@app.route("/achievements")
@login_required
def achievements_page():
    # 检查并授予成就
    check_and_award_achievements(g.user["id"])
    earned = get_user_achievements(g.user["id"])
    earned_types = set(a["achievement_type"] for a in earned)

    # 排行榜（按月借阅量）
    leaderboard = query("""
        SELECT u.id, u.username, u.real_name, u.avatar,
               COUNT(b.id) borrow_count
        FROM users u LEFT JOIN borrows b ON b.user_id = u.id
        WHERE u.role = 'reader'
        GROUP BY u.id ORDER BY borrow_count DESC LIMIT 20
    """)
    my_rank = None
    for i, row in enumerate(leaderboard):
        if row["id"] == g.user["id"]:
            my_rank = i + 1
            break
    # 自己的统计
    stats = {
        "total_borrowed": query("SELECT COUNT(*) c FROM borrows WHERE user_id=?", (g.user["id"],), one=True)["c"],
        "total_comments": query("SELECT COUNT(*) c FROM comments WHERE user_id=?", (g.user["id"],), one=True)["c"],
        "total_ratings": query("SELECT COUNT(*) c FROM ratings WHERE user_id=?", (g.user["id"],), one=True)["c"],
        "total_favorites": query("SELECT COUNT(*) c FROM favorites WHERE user_id=?", (g.user["id"],), one=True)["c"],
    }
    return render_template("achievements.html", earned=earned, earned_types=earned_types,
                           achievement_defs=ACHIEVEMENT_DEFS, leaderboard=leaderboard,
                           my_rank=my_rank, stats=stats)


# ------------------ 密码重置 ------------------
@app.route("/forgot-password", methods=["GET", "POST"])
@csrf_protected
def forgot_password():
    if request.method == "POST":
        account = request.form.get("account", "").strip()
        phone = request.form.get("phone", "").strip()
        new_password = request.form.get("new_password", "").strip()
        new_password2 = request.form.get("new_password2", "").strip()

        if not account or not phone or not new_password:
            flash("请填写完整信息", "warning")
            return redirect(url_for("forgot_password"))
        if new_password != new_password2:
            flash("两次输入的新密码不一致", "warning")
            return redirect(url_for("forgot_password"))
        if len(new_password) < 6:
            flash("新密码至少需要 6 位", "warning")
            return redirect(url_for("forgot_password"))

        # 通过用户名/邮箱 找到用户
        user = query("SELECT * FROM users WHERE username=? OR email=?", (account, account), one=True)
        if not user:
            flash("未找到该账号，请检查用户名或邮箱", "danger")
            return redirect(url_for("forgot_password"))

        # 校验手机号是否匹配
        user_phone = (user["phone"] or "").strip() if user["phone"] else ""
        if not user_phone or user_phone != phone:
            flash("手机号与账号信息不匹配", "danger")
            return redirect(url_for("forgot_password"))

        from werkzeug.security import generate_password_hash as gph
        execute("UPDATE users SET password=? WHERE id=?", (gph(new_password), user["id"]))
        log_action("自助重置密码", f"user={user['username']}")
        flash("密码重置成功，请用新密码登录", "success")
        return redirect(url_for("login"))
    return render_template("forgot_password.html")


# ------------------ 启动 ------------------
if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        print("数据库不存在，正在初始化...")
        from init_db import init_db
        init_db()
    else:
        # 数据库已存在 - 自动补齐新表（收藏/评分/评论/头像）
        print("检查并补齐新表...")
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        new_tables_sql = [
            """CREATE TABLE IF NOT EXISTS favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL, book_id INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, book_id)
            )""",
            """CREATE TABLE IF NOT EXISTS ratings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL, book_id INTEGER NOT NULL,
                score INTEGER NOT NULL CHECK (score >= 1 AND score <= 5),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, book_id)
            )""",
            """CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL, book_id INTEGER NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""",
            """CREATE TABLE IF NOT EXISTS fine_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                borrow_id INTEGER,
                amount REAL NOT NULL DEFAULT 0,
                payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                operator_id INTEGER,
                note TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS wishlists (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                author TEXT,
                isbn TEXT,
                reason TEXT,
                status TEXT DEFAULT 'pending',
                note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""",
            """CREATE TABLE IF NOT EXISTS achievements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                achievement_type TEXT NOT NULL,
                detail TEXT,
                earned_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, achievement_type)
            )""",
            """CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token TEXT NOT NULL UNIQUE,
                security_answer TEXT,
                expires_at TEXT NOT NULL,
                used INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )""",
            """CREATE TABLE IF NOT EXISTS member_tiers (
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
            )""",
            """CREATE TABLE IF NOT EXISTS member_orders (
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
            )""",
        ]
        for sql in new_tables_sql:
            cursor.execute(sql)
        # 检查并补齐 users 列
        cursor.execute("PRAGMA table_info(users)")
        cols = [row[1] for row in cursor.fetchall()]
        for col_name, default in (("avatar", "NULL"),
                                   ("member_tier_id", "NULL"),
                                   ("member_level", "NULL"),
                                   ("member_expire_at", "NULL")):
            if col_name not in cols:
                try:
                    cursor.execute(f"ALTER TABLE users ADD COLUMN {col_name} TEXT DEFAULT {default}")
                    print(f"  已补齐 users.{col_name} 列")
                except Exception as e:
                    print(f"  users.{col_name} 补列失败（忽略）：{e}")
        # 补齐 settings key
        extra_settings = [
            ("alipay_app_id", ""),
            ("alipay_private_key", ""),
            ("alipay_public_key", ""),
            ("alipay_notify_base_url", ""),
            ("alipay_sandbox", "1"),
            ("membership_enabled", "1"),
        ]
        for key, value in extra_settings:
            cursor.execute("SELECT 1 FROM settings WHERE key=?", (key,))
            if not cursor.fetchone():
                cursor.execute("INSERT INTO settings(key, value) VALUES (?,?)", (key, value))
                print(f"  已补齐 settings.{key}")
        # 默认会员等级卡种
        cursor.execute("SELECT COUNT(*) c FROM member_tiers")
        count = cursor.fetchone()[0]
        if count == 0:
            tiers = [
                ("青铜会员", 9.9, 365, 5, 1.0, "基础权益，入门首选，最大可借 5 册", "#a8b5a8", 1, 1),
                ("白银会员", 29.9, 365, 10, 0.9, "热门权益，最大可借 10 册，享 9 折优惠", "#b8b8c9", 1, 2),
                ("黄金会员", 59.9, 365, 15, 0.8, "尊贵权益，最大可借 15 册，享 8 折优惠", "#c9a86a", 1, 3),
                ("白金会员", 199.0, 365, 30, 0.7, "顶级权益，最大可借 30 册，享 7 折优惠", "#5fa87c", 1, 4),
            ]
            cursor.executemany(
                "INSERT INTO member_tiers(name, price, duration_days, max_borrow, discount_rate, description, color, is_active, sort_order) VALUES (?,?,?,?,?,?,?,?,?)",
                tiers,
            )
            print("  已插入默认会员等级卡种")
        conn.commit()
        conn.close()
        print("数据库检查完成。")
    # host="0.0.0.0" 允许局域网内其他设备访问；
    # 若仅本机调试，请改回 "127.0.0.1"
    app.run(host="0.0.0.0", port=5000, debug=True)
