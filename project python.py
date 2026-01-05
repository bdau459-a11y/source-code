import os
import cv2
import json
import sqlite3
import subprocess
import csv
import random
import numpy as np
from pathlib import Path
from tkinter import *
from tkinter import messagebox, filedialog, ttk, simpledialog
from tkinter.scrolledtext import ScrolledText
from PIL import Image, ImageTk
import time
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
try:
    import winsound  # For Windows sound
except ImportError:
    winsound = None
# ================================
# HỆ THỐNG HUY HIỆU (BADGES)
# ================================
BADGE_LEVELS = [
    (1, 0), (2, 100), (3, 250), (4, 500), (5, 800), (6, 1200), (7, 1700), (8, 2500),
    (9, 3000), (10, 3500), (11, 4000), (12, 4500), (13, 5000), (14, 5500), (15, 6000),
    (16, 6500), (17, 7000), (18, 7500), (19, 8000), (20, 8500), (21, 9000), (22, 9500), (23, 10000), (24, 11000),
    (25, 11500), (26, 12000), (27, 12500), (28, 13000), (29, 13500), (30, 14000), (31, 14500), (32, 15000), (33, 16000),
    (34, 16500), (35, 17000), (36, 17500), (37, 18000), (38, 18500), (39, 19000), (40, 20000)
]

BADGE_XP_DICT = dict(BADGE_LEVELS)

def get_badge_info(xp):
    for level, thresh in reversed(BADGE_LEVELS):
        if xp >= thresh:
            if level <= 8:
                badge = "Đồng"
            elif level <= 15:
                badge = "Bạc"
            elif level <= 24:
                badge = "Vàng"
            elif level <= 33:
                badge = "Bạch kim"
            else:
                badge = "Kim cương"
            return level, badge, thresh
    return 1, "Đồng", 0

# ================================
# CÁC THƯ MỤC CHÍNH
# ================================
BASE_DIR = Path(__file__).resolve().parent
FACES_DIR = BASE_DIR / "modelface" / "dlieuface"
MODEL_DIR = BASE_DIR / "modelface" / "models"
MODEL_PATH = MODEL_DIR / "lbph_recognizer.yml"
HISTORY_DB = BASE_DIR / "data" / "history.db"

# ================================
# KHỞI TẠO DATABASE LỊCH SỬ
# ================================
def init_history_db():
    HISTORY_DB.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(HISTORY_DB, timeout=10)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS history(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            total INTEGER,
            correct INTEGER,
            wrong INTEGER,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            duration TEXT,
            score REAL DEFAULT 0
        )
    """)
    # Ensure score column exists (for backward compatibility)
    # Ensure score column exists (for backward compatibility)
    try:
        c.execute("ALTER TABLE history ADD COLUMN score REAL DEFAULT 0")
    except sqlite3.OperationalError:
        pass  # Column already exists
    
    c.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            role TEXT,
            student_id TEXT,
            lecturer_id TEXT,
            password TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS goals(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            num_quizzes INTEGER,
            deadline TEXT,
            email TEXT,
            completed INTEGER DEFAULT 0,
            reminded INTEGER DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_stats(
            username TEXT PRIMARY KEY,
            xp INTEGER DEFAULT 0,
            total_correct INTEGER DEFAULT 0,
            total_quizzes INTEGER DEFAULT 0,
            streak_days INTEGER DEFAULT 0,
            perfect_streak INTEGER DEFAULT 0,
            last_quiz_date TEXT,
            topics_completed TEXT DEFAULT '',
            high_scores TEXT DEFAULT '',
            speed_rank_week INTEGER DEFAULT 0,
            overall_rank_month INTEGER DEFAULT 0,
            personal_record REAL DEFAULT 0,
            average_last_week REAL DEFAULT 0
        )
    """)
    # Add columns if not exist for user_stats
    try:
        c.execute("ALTER TABLE user_stats ADD COLUMN streak_days INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    c.execute("""
        CREATE TABLE IF NOT EXISTS achievements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            description TEXT,
            category TEXT
        )
    """)
    # Add unique index on name to prevent duplicates
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ach_name ON achievements(name)")
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_achievements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            achievement_id INTEGER,
            unlocked_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (achievement_id) REFERENCES achievements (id)
        )
    """)
    # Add unique index to prevent duplicates
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_user_ach ON user_achievements(username, achievement_id)")
    # Insert default achievements
    achievements_data = [
        # Số lượng
        ("Học viên mới", "Hoàn thành bài quiz đầu tiên", "Số lượng"),
        ("Kiên trì", "Hoàn thành 5 bài quiz", "Số lượng"),
        ("Chăm chỉ", "Hoàn thành 20 bài quiz", "Số lượng"),
        ("Nghiện học", "Hoàn thành 50 bài quiz", "Số lượng"),
        ("Siêu sao học tập", "Hoàn thành 100 bài quiz", "Số lượng"),
        ("Bách khoa", "Hoàn thành 200 bài quiz", "Số lượng"),
        # Độ chính xác
        ("Khởi đầu tốt", "Đạt 80% điểm trong một bài quiz", "Độ chính xác"),
        ("Gần như hoàn hảo", "Đạt 90% điểm trong một bài quiz", "Độ chính xác"),
        ("Toàn năng", "Đạt 100% điểm trong một bài quiz", "Độ chính xác"),
        ("Xuất sắc ổn định", "Đạt 100% điểm trong 5 bài quiz liên tiếp", "Độ chính xác"),
        ("Thiên tài", "Đạt 100% điểm trong 10 bài quiz liên tiếp", "Độ chính xác"),
        # Thời gian
        ("Nhanh như chớp", "Hoàn thành bài quiz nhanh hơn 40% so với mục tiêu", "Thời gian"),
        ("Tốc độ ánh sáng", "Hoàn thành bài quiz dưới 50% so với mục tiêu", "Thời gian"),
        ("Người máy", "Trả lời đúng 1 câu hỏi trong vòng 5 giây", "Thời gian"),
        ("Kiên nhẫn", "Hoàn thành bài quiz dài (30+ câu)", "Thời gian"),
        # Chuỗi
        ("Không ngừng nghỉ", "Làm quiz 3 ngày liên tiếp", "Chuỗi"),
        ("Thói quen tốt", "Làm quiz 7 ngày liên tiếp", "Chuỗi"),
        ("Kỷ luật thép", "Làm quiz 30 ngày liên tiếp", "Chuỗi"),
        ("Cuối tuần học tập", "Hoàn thành quiz vào thứ 7 và chủ nhật", "Chuỗi"),
        # Đặc biệt
        ("Nhà thám hiểm", "Thử nghiệm tất cả các chủ đề có sẵn", "Đặc biệt"),
        ("Chuyên gia đa lĩnh vực", "Đạt điểm cao ở 5 chủ đề khác nhau", "Đặc biệt"),
        ("Vua tốc độ", "Giữ vị trí #1 trên bảng xếp hạng tốc độ trong 1 tuần", "Đặc biệt"),
        ("Bất khả chiến bại", "Giữ vị trí #1 trên bảng xếp hạng tổng trong 1 tháng", "Đặc biệt"),
        ("Người tiên phong", "Là người đầu tiên đạt thành tựu đặc biệt", "Đặc biệt"),
        # Cột mốc cá nhân
        ("Cải thiện vượt bậc", "Tăng 30% điểm số trung bình so với tuần trước", "Cột mốc cá nhân"),
        ("Vượt lên chính mình", "Phá kỷ lục điểm số cá nhân", "Cột mốc cá nhân"),
        ("Quay trở lại mạnh mẽ", "Quay lại sau 1 tuần không hoạt động và hoàn thành quiz", "Cột mốc cá nhân"),
    ]
    for name, desc, cat in achievements_data:
        c.execute("INSERT OR IGNORE INTO achievements (name, description, category) VALUES (?, ?, ?)", (name, desc, cat))
    # Add columns if not exist
    try:
        c.execute("ALTER TABLE users ADD COLUMN role TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        c.execute("ALTER TABLE users ADD COLUMN lecturer_id TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        c.execute("ALTER TABLE history ADD COLUMN duration TEXT")
    except sqlite3.OperationalError:
        pass
    # Add unique indexes
    try:
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_student_id ON users(student_id)")
    except sqlite3.OperationalError:
        pass
    try:
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_lecturer_id ON users(lecturer_id)")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

# ================================
# KẾT NỐI DATABASE
# ================================
def get_db_connection(db_path=None):
    if db_path:
        return sqlite3.connect(db_path)
    return sqlite3.connect(BASE_DIR / "quiz.db")

# ================================
# APP CHÍNH
# ================================
class QuizApp:
    def __init__(self, master):
        init_history_db()

        self.master = master
        self.master.withdraw()  # Ẩn cửa sổ chính ban đầu

        self.logged_in_user = None
        

        # Tạo cửa sổ đăng nhập
        self.create_login_window()

        # Chờ đăng nhập thành công
        self.master.wait_window(self.login_win)

        if self.logged_in_user is None:
            self.master.destroy()
            return

        # Sau khi đăng nhập, hiển thị giao diện chính
        self.master.deiconify()
        self.create_main_interface()

    def create_login_window(self):
        self.login_win = Toplevel(self.master)
        self.login_win.title("Đăng nhập / Đăng ký")
        self.login_win.geometry("500x250")
        self.login_win.resizable(False, False)

        Label(self.login_win, text="Chào mừng bạn đến với ứng dụng tạo đề thi và làm bài\nkết hợp theo dõi dữ liệu kết quả tự học của bản thân",
    font=("Arial", 12, "italic", "bold"),
    wraplength=500,
    justify="center",
    fg="#1e6dff"   
).pack(pady=25)


        Button(self.login_win, text="Đăng ký tài khoản", command=self.register_account,bg="#4CAF50", fg="white",font=("Arial", 10, "bold" ),height=2,width=20).pack(pady=10)
        Button(self.login_win, text="Đăng nhập", command=self.login_account,bg="#4CAF50", fg="white",font=("Arial", 10, "bold" ),height=2, width=20).pack(pady=10)

    def create_main_interface(self):
        self.master.title(f"Hệ thống quản lí học tập - Đã đăng nhập: {self.logged_in_user}")
        self.master.geometry("1100x700")

        # ===== HEADER =====
        header_frame = Frame(self.master, bg="#2c3e50", height=80)
        header_frame.pack(fill=X)
        
        # Lấy tên người dùng
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        c.execute("SELECT name FROM users WHERE student_id = ?", (self.logged_in_user,))
        user = c.fetchone()
        c.execute("SELECT xp FROM user_stats WHERE username = ?", (self.logged_in_user,))
        xp_row = c.fetchone()
        current_xp = xp_row[0] if xp_row else 0
        conn.close()
        user_name = user[0] if user else "Unknown"

        # Tiêu đề + User info
        left_header = Frame(header_frame, bg="#2c3e50")
        left_header.pack(side=LEFT, padx=20, pady=15)
        Label(left_header, text="📚 HỆ THỐNG QUẢN LÍ HỌC TẬP CÁ NHÂN", font=("Arial", 16, "bold"), bg="#2c3e50", fg="white").pack()
        Label(left_header, text=f"Xin chào: {user_name}", font=("Arial", 10), bg="#2c3e50", fg="#ecf0f1").pack()

        # Level + XP ở bên phải header
        right_header = Frame(header_frame, bg="#2c3e50")
        right_header.pack(side=RIGHT, padx=20, pady=15)
        level, badge, level_xp = get_badge_info(current_xp)
        next_level = level + 1 if level < 40 else 40
        next_thresh = BADGE_XP_DICT.get(next_level, 20000)
        xp_needed = next_thresh - current_xp if next_level <= 40 else 0
        
        Label(right_header, text=f"⭐ Level {level} ({badge})", font=("Arial", 11, "bold"), bg="#2c3e50", fg="#f39c12").pack()
        Label(right_header, text=f"XP: {current_xp}/{next_thresh}", font=("Arial", 9), bg="#2c3e50", fg="#0fe90b").pack()

        if next_thresh > level_xp:
            progress_value = ((current_xp - level_xp) / (next_thresh - level_xp)) * 100
        else:
            progress_value = 100
        progress = ttk.Progressbar(right_header, orient="horizontal", length=150, mode="determinate", value=progress_value)
        progress.pack()
        self.progress_bar = progress
        self.progress_label = Label(header_frame, text="", font=("Arial", 8), bg="#2c3e50", fg="#ecf0f1")

        # ===== MAIN CONTENT =====
        main_frame = Frame(self.master)
        main_frame.pack(fill=BOTH, expand=True, padx=10, pady=10)

        # ===== NHÓM PRIMARY ACTIONS (Giữa, nổi bật) =====
        primary_frame = LabelFrame(main_frame, text="🎯 HÀNH ĐỘNG CHÍNH", font=("Arial", 12, "bold"), bg="#ecf0f1")
        primary_frame.pack(fill=X, pady=10)
        
        primary_buttons = Frame(primary_frame, bg="#ecf0f1")
        primary_buttons.pack(fill=X, padx=10, pady=10)
        
        Button(primary_buttons, text="📝 Làm Quiz", command=self.open_quiz_selection, 
               bg="#27ae60", fg="white", font=("Arial", 12, "bold"), width=20, height=2).pack(side=LEFT, padx=10, pady=5)
        
        Button(primary_buttons, text="📋 Tạo bộ đề tự động", command=self.open_auto_create_exam,
               bg="#3498db", fg="white", font=("Arial", 12, "bold"), width=20, height=2).pack(side=LEFT, padx=10, pady=5)

        # ===== NHÓM MONITORING (Dashboard - Thông tin nhanh) =====
        monitoring_frame = LabelFrame(main_frame, text="📊 DỮ LIỆU HỌC TẬP CỦA CÁ NHÂN", font=("Arial", 12, "bold"), bg="#ecf0f1")
        monitoring_frame.pack(fill=X, pady=10)
        
        # Lấy dữ liệu thống kê
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        # Lấy tổng số bài và câu đúng từ history
        c.execute("SELECT SUM(total) as total_q, SUM(correct) as total_correct FROM history WHERE username = ?", (self.logged_in_user,))
        result = c.fetchone()
        total_q = result[0] if result[0] else 0
        total_correct = result[1] if result[1] else 0
        
        # Lấy số bài làm từ history
        c.execute("SELECT COUNT(*) FROM history WHERE username = ?", (self.logged_in_user,))
        history_count = c.fetchone()[0]
        
        # Tính chuỗi học tập từ history
        c.execute("SELECT timestamp FROM history WHERE username = ? ORDER BY timestamp ASC", (self.logged_in_user,))
        history_rows = c.fetchall()
        conn.close()
        
        # Tính streak từ dữ liệu lịch sử
        current_streak = 0
        if history_rows:
            dates = sorted(set(datetime.strptime(r[0], "%Y-%m-%d %H:%M:%S").date() for r in history_rows))
            streak = 1
            prev_date = None
            for date in dates:
                if prev_date and (date - prev_date).days == 1:
                    streak += 1
                else:
                    streak = 1
                prev_date = date
            # Kiểm tra chuỗi hiện tại (nếu ngày cuối cùng là hôm nay hoặc hôm qua)
            today = datetime.now().date()
            if dates and (today - dates[-1]).days <= 1:
                current_streak = streak
            else:
                current_streak = 0
        
        # Tính điểm trung bình đúng
        avg_score = (total_correct / total_q * 100) if total_q > 0 else 0

        # Thẻ thông tin
        cards_frame = Frame(monitoring_frame, bg="#ecf0f1")
        cards_frame.pack(fill=X, padx=10, pady=10)
        
        # Thẻ 1: Tổng bài làm (Xanh)
        card1 = Frame(cards_frame, bg="#3498db", width=150, height=80)
        card1.pack(side=LEFT, padx=5, pady=5)
        Label(card1, text="📚", font=("Arial", 20), bg="#3498db").pack()
        Label(card1, text=f"Tổng bài làm\n{history_count}", font=("Arial", 10, "bold"), bg="#3498db", fg="white").pack()
        
        # Thẻ 2: Chuỗi học tập (Vàng)
        card2 = Frame(cards_frame, bg="#f39c12", width=150, height=80)
        card2.pack(side=LEFT, padx=5, pady=5)
        Label(card2, text="🔥", font=("Arial", 20), bg="#f39c12").pack()
        Label(card2, text=f"Chuỗi học\n{current_streak} ngày", font=("Arial", 10, "bold"), bg="#f39c12", fg="white").pack()
        
        # Thẻ 3: Điểm trung bình (Đỏ)
        card3 = Frame(cards_frame, bg="#e74c3c", width=150, height=80)
        card3.pack(side=LEFT, padx=5, pady=5)
        Label(card3, text="⭐", font=("Arial", 20), bg="#e74c3c").pack()
        Label(card3, text=f"Điểm TB\n{avg_score:.1f}%", font=("Arial", 10, ), bg="#e74c3c", fg="white").pack()
        
        # Nút xem chi tiết
        monitor_btn_frame = Frame(monitoring_frame, bg="#ecf0f1")
        monitor_btn_frame.pack(fill=X, padx=10, pady=5)
        Button(monitor_btn_frame, text="📈 Xem dữ liệu học tập chi tiết", command=self.open_progress_window,
               bg="#9b59b6", fg="white", font=("Arial", 10, "bold"), width=30).pack(side=LEFT, padx=5)
        Button(monitor_btn_frame, text="📜 Lịch sử bài làm", command=self.open_history_window,
               bg="#1abc9c", fg="white", font=("Arial", 10, "bold"), width=30).pack(side=LEFT, padx=5)

        # ===== NHÓM CONFIGURATION (Cải đặt) - Dạng Sidebar nhỏ =====
        config_frame = LabelFrame(main_frame, text="⚙️ CÀI ĐẶT VÀ QUẢN LÝ", font=("Arial", 12, "bold"), bg="#ecf0f1")
        config_frame.pack(fill=X, pady=10)
        
        config_buttons = Frame(config_frame, bg="#ecf0f1")
        config_buttons.pack(fill=X, padx=10, pady=10)
        
        Button(config_buttons, text="📂 Quản lý đề thi", command=self.open_question_form,
               bg="#e67e22", fg="white", font=("Arial", 10, "bold"), width=20, relief=FLAT, cursor="hand2").pack(side=LEFT, padx=5, pady=5)
        Button(config_buttons, text="🎯 Thiết lập mục tiêu", command=self.open_set_goal_window,
               bg="#3498db", fg="white", font=("Arial", 10, "bold"), width=20, relief=FLAT, cursor="hand2").pack(side=LEFT, padx=5, pady=5)
        Button(config_buttons, text="🏆 Danh hiệu", command=self.open_levels_window,
               bg="#9b59b6", fg="white", font=("Arial", 10, "bold"), width=20, relief=FLAT, cursor="hand2").pack(side=LEFT, padx=5, pady=5)

        # ===== FOOTER (Đăng xuất) =====
        footer_frame = Frame(self.master, bg="#2c3e50")
        footer_frame.pack(fill=X)
        
        # Developer Credit
        credit_label = Label(footer_frame, text="Dev by 2ngonese python team🐧", 
                            font=("Arial", 12), bg="#2c3e50", fg="#ecf0f1")
        credit_label.pack(side=LEFT, anchor=CENTER,padx=10, pady=10)
        
        footer_buttons = Frame(footer_frame, bg="#2c3e50")
        footer_buttons.pack(side=RIGHT, padx=10, pady=10)
        
        Button(footer_buttons, text="🔙 Đăng xuất", command=self.logout_account,
               bg="#e74c3c", fg="white", font=("Arial", 10, "bold"), width=15).pack(side=LEFT, padx=5)
        Button(footer_buttons, text="❌ Xóa tài khoản", command=self.delete_account,
               bg="#c0392b", fg="white", font=("Arial", 10, "bold"), width=15).pack(side=LEFT, padx=5)



        # Trạng thái bài
        self.question_data = []
        self.current_q = 0
        self.correct_count = 0
        self.answer_var = None
        self.radio_buttons = []
        self.answer_col_index = None
        self.user_answers = {}  # lưu đáp án người dùng theo chỉ số câu

        

        # Question management
        self.selected_folder = None
        self.DB_PATH = None

    def update_progress_bar(self):
        # Lấy XP hiện tại
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        c.execute("SELECT xp FROM user_stats WHERE username = ?", (self.logged_in_user,))
        xp_row = c.fetchone()
        current_xp = xp_row[0] if xp_row else 0
        conn.close()

        # Tính level và badge
        level, badge, level_xp = get_badge_info(current_xp)

        # Next level
        next_level = level + 1 if level < 40 else 40
        next_thresh = BADGE_XP_DICT.get(next_level, 20000)
        xp_needed = next_thresh - current_xp if next_level <= 40 else 0

        # Progress value
        if next_thresh > level_xp:
            progress_value = ((current_xp - level_xp) / (next_thresh - level_xp)) * 100
        else:
            progress_value = 100

        # Cập nhật progress bar
        self.progress_bar['value'] = progress_value

        # Cập nhật label
        text = f"Level {level} ({badge}): {current_xp} / {next_thresh} XP (còn {xp_needed} XP)"
        self.progress_label.config(text=text)

    # ================================
    # ĐĂNG KÝ TÀI KHOẢN
    # ================================
    def register_account(self):
        reg_win = Toplevel(self.login_win)
        reg_win.title("Đăng ký tài khoản")
        reg_win.geometry("450x450")
        reg_win.configure(bg="#f5f7fa")
        reg_win.resizable(False, False)

        # Header
        header_frame = Frame(reg_win, bg="#4CAF50", height=70)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)
        
        Label(header_frame, text="📝 ĐĂNG KÝ TÀI KHOẢN MỚI", font=("Arial", 14, "bold"), 
              bg="#4CAF50", fg="white").pack(pady=(15, 5))
        Label(header_frame, text="Vui lòng nhập thông tin của bạn", font=("Arial", 10), 
              bg="#4CAF50", fg="#ecf0f1").pack(pady=(0, 10))

        # Content frame
        content_frame = Frame(reg_win, bg="#f5f7fa")
        content_frame.pack(fill=BOTH, expand=True, padx=20, pady=20)

        # Name field
        Label(content_frame, text="👤 Tên của bạn:", font=("Arial", 11, "bold"), 
              bg="#f5f7fa", fg="#2C3E50").pack(anchor=W, pady=(0, 5))
        name_entry = Entry(content_frame, font=("Arial", 11), relief=SOLID, bd=1)
        name_entry.pack(fill=X, pady=(0, 15))

        # Student ID field
        Label(content_frame, text="🎓 Mã số sinh viên:", font=("Arial", 11, "bold"), 
              bg="#f5f7fa", fg="#2C3E50").pack(anchor=W, pady=(0, 5))
        
        id_entry = Entry(content_frame, font=("Arial", 11), relief=SOLID, bd=1)
        id_entry.pack(fill=X, pady=(0, 5))
        
        help_text = Label(content_frame, 
                         text="💡 Ghi chú: Mã sinh viên phải là dãy số tự nhiên (ví dụ: 123456789)\nKhông được chứa chữ, dấu, hoặc ký tự đặc biệt", 
                         font=("Arial", 9), bg="#f5f7fa", fg="#7f8c8d", justify=LEFT)
        help_text.pack(anchor=W, pady=(0, 15))

        # Status message label
        status_label = Label(content_frame, text="", font=("Arial", 10), 
                            bg="#f5f7fa", fg="#E74C3C")
        status_label.pack(anchor=W, pady=(0, 10))

        def validate_and_register():
            name = name_entry.get().strip()
            id_value = id_entry.get().strip()
            
            # Xóa thông báo cũ
            status_label.config(text="")
            
            # Kiểm tra nhập đầy đủ
            if not name or not id_value:
                status_label.config(text="❌ Vui lòng nhập đầy đủ thông tin!")
                messagebox.showerror("Lỗi", "Vui lòng nhập đầy đủ thông tin!")
                return
            
            # Kiểm tra tên không được quá ngắn
            if len(name) < 3:
                status_label.config(text="❌ Tên phải có ít nhất 3 ký tự!")
                messagebox.showerror("Lỗi", "Tên phải có ít nhất 3 ký tự!")
                return
            
            # Kiểm tra mã sinh viên phải là dãy số tự nhiên
            if not id_value.isdigit():
                error_msg = "❌ Mã sinh viên phải là dãy số tự nhiên!\nKhông được chứa chữ, dấu, hoặc ký tự đặc biệt"
                status_label.config(text=error_msg)
                messagebox.showerror("Lỗi", 
                    "Mã số sinh viên không hợp lệ!\n\n" +
                    "✓ Yêu cầu: Mã sinh viên phải là dãy số tự nhiên\n" +
                    "✗ Không được phép: Chữ cái, dấu, ký tự đặc biệt\n\n" +
                    "Ví dụ đúng: 123456789\n" +
                    "Ví dụ sai: 12AB, 123-456, 123.456\n\n" +
                    "Vui lòng đăng ký lại!")
                return
            
            # Kiểm tra độ dài mã sinh viên hợp lý
            if len(id_value) < 5 or len(id_value) > 15:
                status_label.config(text="❌ Mã sinh viên phải từ 5-15 chữ số!")
                messagebox.showerror("Lỗi", "Mã sinh viên phải từ 5-15 chữ số!")
                return
            
            role = "sinh viên"  # Mặc định
            password = id_value  # password là ID
            
            # Kiểm tra xem ID đã tồn tại chưa
            conn = sqlite3.connect(HISTORY_DB)
            c = conn.cursor()
            c.execute("SELECT * FROM users WHERE student_id = ?", (id_value,))
            if c.fetchone():
                status_label.config(text="❌ Mã sinh viên này đã được đăng ký!")
                messagebox.showerror("Lỗi", 
                    f"Mã sinh viên {id_value} đã được đăng ký trong hệ thống!\n\n" +
                    "Vui lòng nhập mã sinh viên khác hoặc đăng nhập nếu bạn đã có tài khoản.")
                conn.close()
                return
            
            try:
                c.execute("INSERT INTO users (name, role, student_id, password) VALUES (?, ?, ?, ?)", 
                         (name, role, id_value, password))
                conn.commit()
                status_label.config(text="✓ Đăng ký thành công!")
                messagebox.showinfo("Thành công", 
                    f"✓ Đăng ký thành công!\n\n" +
                    f"Tên: {name}\n" +
                    f"Mã sinh viên: {id_value}\n\n" +
                    "Bây giờ bạn có thể đăng nhập!")
                reg_win.destroy()
            except sqlite3.IntegrityError:
                status_label.config(text="❌ Lỗi: Mã sinh viên đã tồn tại!")
                messagebox.showerror("Lỗi", "Mã sinh viên đã tồn tại!")
            finally:
                conn.close()

        # Button frame
        button_frame = Frame(content_frame, bg="#f5f7fa")
        button_frame.pack(fill=X, pady=(10, 0))

        Button(button_frame, text="✓ Đăng ký", command=validate_and_register, 
               font=("Arial", 11, "bold"), bg="#4CAF50", fg="white", 
               relief=RAISED, bd=2, activebackground="#45a049", width=12).pack(side=LEFT, padx=5)
        
        Button(button_frame, text="✕ Hủy", command=reg_win.destroy, 
               font=("Arial", 11, "bold"), bg="#E74C3C", fg="white", 
               relief=RAISED, bd=2, activebackground="#c0392b", width=12).pack(side=LEFT, padx=5)

    # ================================
    # ĐĂNG NHẬP
    # ================================
    def login_account(self):
        login_win = Toplevel(self.login_win)
        login_win.title("Đăng nhập")
        login_win.geometry("450x350")
        login_win.configure(bg="#f5f7fa")
        login_win.resizable(False, False)

        # Header
        header_frame = Frame(login_win, bg="#4A90E2", height=70)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)
        
        Label(header_frame, text="🔐 ĐĂNG NHẬP TÀI KHOẢN", font=("Arial", 14, "bold"), 
              bg="#4A90E2", fg="white").pack(pady=(15, 5))
        Label(header_frame, text="Nhập thông tin để truy cập hệ thống", font=("Arial", 10), 
              bg="#4A90E2", fg="#ecf0f1").pack(pady=(0, 10))

        # Content frame
        content_frame = Frame(login_win, bg="#f5f7fa")
        content_frame.pack(fill=BOTH, expand=True, padx=20, pady=20)

        # Name field
        Label(content_frame, text="👤 Tên của bạn:", font=("Arial", 11, "bold"), 
              bg="#f5f7fa", fg="#2C3E50").pack(anchor=W, pady=(0, 5))
        name_entry = Entry(content_frame, font=("Arial", 11), relief=SOLID, bd=1)
        name_entry.pack(fill=X, pady=(0, 15))

        # Student ID field
        Label(content_frame, text="🎓 Mã số sinh viên:", font=("Arial", 11, "bold"), 
              bg="#f5f7fa", fg="#2C3E50").pack(anchor=W, pady=(0, 5))
        
        id_entry = Entry(content_frame, font=("Arial", 11), relief=SOLID, bd=1)
        id_entry.pack(fill=X, pady=(0, 15))

        # Status message label
        status_label = Label(content_frame, text="", font=("Arial", 10), 
                            bg="#f5f7fa", fg="#E74C3C")
        status_label.pack(anchor=W, pady=(0, 10))

        def validate_and_login():
            name = name_entry.get().strip()
            id_value = id_entry.get().strip()
            
            # Xóa thông báo cũ
            status_label.config(text="")
            
            if not name or not id_value:
                status_label.config(text="❌ Vui lòng nhập đầy đủ thông tin!")
                messagebox.showerror("Lỗi", "Vui lòng nhập đầy đủ thông tin!")
                return
            
            # Kiểm tra mã sinh viên phải là dãy số tự nhiên
            if not id_value.isdigit():
                status_label.config(text="❌ Mã sinh viên phải là dãy số tự nhiên!")
                messagebox.showerror("Lỗi", 
                    "Mã sinh viên phải là dãy số tự nhiên!\n" +
                    "(Không được chứa chữ, dấu, hoặc ký tự đặc biệt)")
                return
            
            role = "sinh viên"  # Mặc định
            conn = sqlite3.connect(HISTORY_DB)
            c = conn.cursor()
            c.execute("SELECT name FROM users WHERE name = ? AND role = ? AND student_id = ? AND password = ?", 
                     (name, role, id_value, id_value))
            user = c.fetchone()
            conn.close()
            
            if user:
                self.logged_in_user = id_value
                self.user_role = role
                status_label.config(text=f"✓ Đăng nhập thành công! Chào {user[0]}")
                messagebox.showinfo("Thành công", f"✓ Đăng nhập thành công!\nChào {user[0]}")
                login_win.destroy()
                self.login_win.destroy()
            else:
                status_label.config(text="❌ Sai thông tin đăng nhập hoặc chưa đăng ký!")
                messagebox.showerror("Lỗi", 
                    "❌ Sai thông tin đăng nhập!\n\n" +
                    "• Kiểm tra lại tên và mã sinh viên\n" +
                    "• Nếu chưa có tài khoản, vui lòng đăng ký trước")

        # Button frame
        button_frame = Frame(content_frame, bg="#f5f7fa")
        button_frame.pack(fill=X, pady=(10, 0))

        Button(button_frame, text="✓ Đăng nhập", command=validate_and_login, 
               font=("Arial", 11, "bold"), bg="#4A90E2", fg="white", 
               relief=RAISED, bd=2, activebackground="#357ABD", width=12).pack(side=LEFT, padx=5)
        
        Button(button_frame, text="✕ Hủy", command=login_win.destroy, 
               font=("Arial", 11, "bold"), bg="#E74C3C", fg="white", 
               relief=RAISED, bd=2, activebackground="#c0392b", width=12).pack(side=LEFT, padx=5)

    # ================================
    # THU THẬP FACE
    # ================================
    # ================================
    
    # ================================
    # IMPORT QUESTIONS FROM FILE
    # ================================
    def open_import_window(self):
        # Choose source file
        path = filedialog.askopenfilename(
            title="Chọn file câu hỏi (json/csv/xlsx)",
            filetypes=[("JSON", "*.json"), ("CSV", "*.csv"), ("Excel", "*.xlsx"), ("All files", "*")]
        )
        if not path:
            return

        # Ask where to save resulting DB
        dest = filedialog.asksaveasfilename(title="Lưu file DB", defaultextension=".db",
                                            filetypes=[("SQLite DB", "*.db")])
        if not dest:
            return

        try:
            questions = self._parse_questions_from_file(path)
        except Exception as e:
            messagebox.showerror("Lỗi đọc file", str(e))
            return

        if not questions:
            messagebox.showwarning("Không có câu hỏi", "Không tìm thấy câu hỏi hợp lệ trong file.")
            return

        try:
            self._create_db_from_questions(questions, dest)
        except Exception as e:
            messagebox.showerror("Lỗi lưu DB", str(e))
            return

        messagebox.showinfo("Thành công", f"Đã tạo DB: {dest} ({len(questions)} câu)")

    def open_auto_create_exam(self):
        # Chọn file nguồn câu hỏi
        path = filedialog.askopenfilename(
            title="Chọn file câu hỏi nguồn (json/csv/xlsx)",
            filetypes=[("JSON", "*.json"), ("CSV", "*.csv"), ("Excel", "*.xlsx"), ("All files", "*")]
        )
        if not path:
            return

        # Nhập tên bộ đề thi
        exam_name = simpledialog.askstring("Tên bộ đề thi", "Nhập tên cho bộ đề thi:")
        if not exam_name:
            return

        try:
            questions = self._parse_questions_from_file(path)
        except Exception as e:
            messagebox.showerror("Lỗi đọc file", str(e))
            return

        if not questions:
            messagebox.showwarning("Không có câu hỏi", "File không chứa câu hỏi hợp lệ.")
            return

        # Sử dụng tất cả câu hỏi
        selected_questions = questions

        # Tạo thư mục cho bộ đề thi
        exams_dir = BASE_DIR / "exams"
        exams_dir.mkdir(exist_ok=True)
        exam_dir = exams_dir / exam_name
        exam_dir.mkdir(exist_ok=True)

        # Tạo DB
        db_path = exam_dir / "questions.db"
        try:
            self._create_db_from_questions(selected_questions, str(db_path))
        except Exception as e:
            messagebox.showerror("Lỗi lưu DB", str(e))
            return

        messagebox.showinfo("Thành công", f"Đã tạo bộ đề thi '{exam_name}' với {len(questions)} câu hỏi!")

    def open_question_form(self):
        self.open_question_management()

    # ================================
    # CHỌN BỘ ĐỀ THI ĐỂ LÀM QUIZ
    # ================================
    def open_quiz_selection(self):
        exams_dir = BASE_DIR / "exams"
        if not exams_dir.exists():
            messagebox.showerror("Lỗi", "Không có bộ đề thi nào!")
            return

        exam_folders = [f for f in exams_dir.iterdir() if f.is_dir() and (f / "questions.db").exists()]
        if not exam_folders:
            messagebox.showerror("Lỗi", "Không có bộ đề thi nào có câu hỏi!")
            return

        win = Toplevel(self.master)
        win.title("Chọn bộ đề thi để làm quiz")
        win.geometry("550x600")
        win.resizable(False, False)

        # Header
        header_frame = Frame(win, bg="#3498db", height=80)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)
        
        Label(header_frame, text="📝 CHỌN BỘ ĐỀ THI", font=("Arial", 18, "bold"), bg="#3498db", fg="white").pack(pady=(15, 5))
        Label(header_frame, text="Hãy chọn bộ đề bạn muốn làm quiz", font=("Arial", 11), bg="#3498db", fg="#ecf0f1").pack(pady=(0, 10))

        # Content frame
        content_frame = Frame(win, bg="#f8f9fa")
        content_frame.pack(fill=BOTH, expand=True, padx=15, pady=15)

        Label(content_frame, text="Danh sách bộ đề thi:", font=("Arial", 12, "bold"), bg="#f8f9fa", fg="#2c3e50").pack(anchor=W, pady=(0, 10))

        # Listbox with scrollbar
        listbox_frame = Frame(content_frame, bg="white", relief=RIDGE, bd=1)
        listbox_frame.pack(fill=BOTH, expand=True, pady=(0, 15))

        scrollbar = Scrollbar(listbox_frame)
        scrollbar.pack(side=RIGHT, fill=Y)

        listbox = Listbox(listbox_frame, width=60, height=15, yscrollcommand=scrollbar.set, 
                         font=("Arial", 11), bg="white", fg="#2c3e50", relief=FLAT,
                         selectmode=SINGLE, activestyle="none", highlightthickness=0)
        listbox.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.config(command=listbox.yview)

        for folder in exam_folders:
            listbox.insert(END, f"  📚 {folder.name}")

        def select_quiz():
            sel = listbox.curselection()
            if not sel:
                messagebox.showwarning("Cảnh báo", "Vui lòng chọn một bộ đề thi!")
                return
            selected_name = listbox.get(sel[0]).replace("  📚 ", "").strip()
            db_path = exams_dir / selected_name / "questions.db"
            win.destroy()
            
            # Hỏi thời gian dự kiến hoàn thành
            expected_time = simpledialog.askinteger("Thời gian dự kiến", "Nhập thời gian dự kiến hoàn thành (phút)\n(nhập 0 để không thiết lập):", minvalue=0)
            if expected_time is None:
                return  # Hủy
            self.open_quiz_window(str(db_path), expected_time)

        # Button frame
        button_frame = Frame(content_frame, bg="#f8f9fa")
        button_frame.pack(fill=X, pady=(0, 0))

        Button(button_frame, text="✓ Chọn bộ đề", command=select_quiz, width=25, bg="#3498db", fg="white",
               font=("Arial", 11, "bold"), padx=20, pady=10, relief=FLAT, cursor="hand2",
               activebackground="#2980b9", activeforeground="white").pack(side=LEFT, padx=5)
        
        Button(button_frame, text="✕ Hủy", command=win.destroy, width=15, bg="#95a5a6", fg="white",
               font=("Arial", 11), padx=10, pady=10, relief=FLAT, cursor="hand2",
               activebackground="#7f8c8d", activeforeground="white").pack(side=LEFT, padx=5)

    # ================================
    # QUẢN LÝ CÂU HỎI THỦ CÔNG
    # ================================
    def open_question_management(self):
        if not self.select_exam_folder():
            return
        self.init_question_db()
        self.open_question_input_window()

    def select_exam_folder(self):
        # Tạo thư mục exams nếu chưa có
        exams_dir = BASE_DIR / "exams"
        exams_dir.mkdir(exist_ok=True)
        
        # Dialog chọn lựa
        choice_win = Toplevel(self.master)
        choice_win.title("Quản lý bộ đề thi")
        choice_win.geometry("600x400")
        choice_win.resizable(False, False)
        
        # Header
        header_frame = Frame(choice_win, bg="#8e44ad", height=70)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)
        
        Label(header_frame, text="⚙️ QUẢN LÝ BỘ ĐỀ THI", font=("Arial", 16, "bold"), bg="#8e44ad", fg="white").pack(pady=(12, 3))
        Label(header_frame, text="Chọn hoặc tạo bộ đề thi của bạn", font=("Arial", 10), bg="#8e44ad", fg="#ecf0f1").pack(pady=(0, 8))

        # Content frame
        content_frame = Frame(choice_win, bg="#f8f9fa")
        content_frame.pack(fill=BOTH, expand=True, padx=15, pady=15)

        Label(content_frame, text="Bạn muốn làm gì?", font=("Arial", 11, "bold"), bg="#f8f9fa", fg="#2c3e50").pack(anchor=W, pady=(0, 15))
        
        def choose_existing():
            choice_win.destroy()
            folder = filedialog.askdirectory(title="Chọn bộ đề thi đã có", initialdir=str(exams_dir))
            if folder:
                self.selected_folder = Path(folder)
                self.DB_PATH = self.selected_folder / "questions.db"
                return True
            return False
        
        def create_new():
            choice_win.destroy()
            name = simpledialog.askstring("Tạo bộ đề thi mới", "Nhập tên bộ đề thi:")
            if name:
                self.selected_folder = exams_dir / name.strip()
                self.selected_folder.mkdir(exist_ok=True)
                self.DB_PATH = self.selected_folder / "questions.db"
                return True
            return False
        
        def delete_exam_folder():
            folder = filedialog.askdirectory(title="Chọn bộ đề thi để xóa", initialdir=str(exams_dir))
            if not folder:
                return
            confirm = messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn xóa toàn bộ bộ đề thi '{Path(folder).name}'? Hành động này không thể hoàn tác!")
            if not confirm:
                return
            import shutil
            try:
                shutil.rmtree(folder)
                messagebox.showinfo("Thành công", f"Đã xóa bộ đề thi '{Path(folder).name}'!")
            except Exception as e:
                messagebox.showerror("Lỗi", f"Không thể xóa: {str(e)}")
        
        # Buttons
        btn_frame = Frame(content_frame, bg="#f8f9fa")
        btn_frame.pack(fill=X, pady=(10, 0))

        Button(btn_frame, text="✅ Chọn đề thi có sẵn", command=lambda: choose_existing(), width=28, bg="#3498db", fg="white",
               font=("Arial", 10, "bold"), padx=12, pady=12, relief=FLAT, cursor="hand2",
               activebackground="#2980b9", activeforeground="white").pack(pady=8, fill=X)
        
        Button(btn_frame, text="➕ Tạo bộ đề thi mới", command=lambda: create_new(), width=28, bg="#27ae60", fg="white",
               font=("Arial", 10, "bold"), padx=12, pady=12, relief=FLAT, cursor="hand2",
               activebackground="#229954", activeforeground="white").pack(pady=8, fill=X)
        
        Button(btn_frame, text="🗑️ Xóa bộ đề thi", command=delete_exam_folder, width=28, bg="#e74c3c", fg="white",
               font=("Arial", 10, "bold"), padx=12, pady=12, relief=FLAT, cursor="hand2",
               activebackground="#c0392b", activeforeground="white").pack(pady=8, fill=X)
        
        self.master.wait_window(choice_win)
        
        if self.DB_PATH is None:
            return False
        return True

    def init_question_db(self):
        if self.DB_PATH is None:
            return
        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct TEXT NOT NULL
            )
        ''')
        conn.commit()
        conn.close()

    def open_question_input_window(self):
        win = Toplevel(self.master)
        win.title("Tạo câu hỏi trắc nghiệm")
        win.geometry("600x700")

        self.editing_id = None  # ID câu hỏi đang chỉnh sửa, None nếu tạo mới
        self.current_question_index = -1  # Chỉ số câu hỏi hiện tại trong danh sách

        # Nhập câu hỏi
        Label(win, text="Nhập câu hỏi:", wraplength=600, justify="left").pack(pady=5)
        entry_question = Text(win, height=4, width=63, wrap="word")
        entry_question.pack()
        self.entry_question = entry_question

        # Các đáp án
        Label(win, text="Đáp án A:").pack(pady=2)
        entry_a = Entry(win, width=50)
        entry_a.pack()
        self.entry_a = entry_a

        Label(win, text="Đáp án B:").pack(pady=2)
        entry_b = Entry(win, width=50)
        entry_b.pack()
        self.entry_b = entry_b

        Label(win, text="Đáp án C:").pack(pady=2)
        entry_c = Entry(win, width=50)
        entry_c.pack()
        self.entry_c = entry_c

        Label(win, text="Đáp án D:").pack(pady=2)
        entry_d = Entry(win, width=50)
        entry_d.pack()
        self.entry_d = entry_d

        # Đáp án đúng - Sử dụng buttons để chọn
        Label(win, text="Đáp án đúng (Chọn một):").pack(pady=5)
        
        # Biến để lưu lựa chọn hiện tại
        self.selected_correct = StringVar(value="")
        
        # Toolbar với 4 nút để chọn đáp án đúng
        correct_frame = Frame(win)
        correct_frame.pack(pady=5)
        
        def select_correct(letter):
            self.selected_correct.set(letter)
            for letter_choice in ["A", "B", "C", "D"]:
                if letter_choice == letter:
                    self.correct_buttons[letter_choice].config(bg="#27AE60", fg="white")
                else:
                    self.correct_buttons[letter_choice].config(bg="#95A5A6", fg="white")
        
        correct_buttons = {}
        for letter in ["A", "B", "C", "D"]:
            btn = Button(correct_frame, text=letter, width=8, height=2, 
                        bg="#95A5A6", fg="white", font=("Arial", 12, "bold"),
                        command=lambda l=letter: select_correct(l))
            btn.pack(side=LEFT, padx=5)
            correct_buttons[letter] = btn
        
        self.correct_buttons = correct_buttons

        # Nút điều hướng
        nav_frame = Frame(win)
        nav_frame.pack(pady=5)
        self.prev_btn = Button(nav_frame, text="Câu hỏi trước", command=self.prev_question_edit)
        self.prev_btn.pack(side=LEFT, padx=5)
        self.next_btn = Button(nav_frame, text="Câu hỏi tiếp theo", command=self.next_question_edit)
        self.next_btn.pack(side=LEFT, padx=5)

        # Nút lưu
        Button(win, text="Lưu câu hỏi", command=self.save_question, bg="#4CAF50", fg="white", width=20).pack(pady=5)

        # Nút xóa câu hỏi được chọn
        Button(win, text="Xóa câu hỏi được chọn", command=self.delete_selected_question, bg="#f44336", fg="white", width=35).pack(pady=5)

        # Nút hiển thị danh sách
        Button(win, text="Hiển thị danh sách câu hỏi", command=self.show_questions, bg="#2196F3", fg="white", width=35).pack(pady=5)

        # Nút xóa toàn bộ
        Button(win, text="Xóa toàn bộ các câu hỏi có trong đề thi", command=self.delete_all_questions, bg="#FF5722", fg="white", width=35).pack(pady=10)

    def prev_question_edit(self):
        if self.editing_id is None:
            messagebox.showerror("Lỗi", "Chưa chọn câu hỏi để chỉnh sửa!")
            return

        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute("SELECT id FROM questions ORDER BY id")
        rows = [row[0] for row in c.fetchall()]
        conn.close()

        if self.editing_id in rows:
            current_index = rows.index(self.editing_id)
            if current_index > 0:
                self.editing_id = rows[current_index - 1]
                self.load_question_by_id(self.editing_id)
            else:
                messagebox.showinfo("Thông báo", "Đây là câu hỏi đầu tiên!")

    def next_question_edit(self):
        if self.editing_id is None:
            messagebox.showerror("Lỗi", "Chưa chọn câu hỏi để chỉnh sửa!")
            return

        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute("SELECT id FROM questions ORDER BY id")
        rows = [row[0] for row in c.fetchall()]
        conn.close()

        if self.editing_id in rows:
            current_index = rows.index(self.editing_id)
            if current_index < len(rows) - 1:
                self.editing_id = rows[current_index + 1]
                self.load_question_by_id(self.editing_id)
            else:
                messagebox.showinfo("Thông báo", "Đây là câu hỏi cuối cùng!")

    def load_question_by_id(self, q_id):
        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute("SELECT * FROM questions WHERE id = ?", (q_id,))
        row = c.fetchone()
        conn.close()
        if row:
            self.entry_question.delete("1.0", END)
            self.entry_question.insert("1.0", row[1])
            self.entry_a.delete(0, END)
            self.entry_a.insert(0, row[2])
            self.entry_b.delete(0, END)
            self.entry_b.insert(0, row[3])
            self.entry_c.delete(0, END)
            self.entry_c.insert(0, row[4])
            self.entry_d.delete(0, END)
            self.entry_d.insert(0, row[5])
            correct_letter = row[6].upper()
            self.selected_correct.set(correct_letter)
            # Cập nhật màu của buttons
            for letter in ["A", "B", "C", "D"]:
                if letter == correct_letter:
                    self.correct_buttons[letter].config(bg="#27AE60", fg="white")
                else:
                    self.correct_buttons[letter].config(bg="#95A5A6", fg="white")
            self.editing_id = q_id

    def save_question(self):
        q = self.entry_question.get("1.0", END).strip()
        a = self.entry_a.get().strip()
        b = self.entry_b.get().strip()
        c_op = self.entry_c.get().strip()
        d = self.entry_d.get().strip()
        correct = self.selected_correct.get().strip()

        if not all([q, a, b, c_op, d, correct]):
            messagebox.showerror("Lỗi", "Vui lòng nhập đầy đủ thông tin và chọn đáp án đúng!")
            return

        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        if self.editing_id is not None:
            # Update
            c.execute(
                "UPDATE questions SET question=?, option_a=?, option_b=?, option_c=?, option_d=?, correct=? WHERE id=?",
                (q, a, b, c_op, d, correct, self.editing_id)
            )
            messagebox.showinfo("Thành công", "Câu hỏi đã được cập nhật!")
        else:
            # Insert
            c.execute(
                "INSERT INTO questions (question, option_a, option_b, option_c, option_d, correct) VALUES (?, ?, ?, ?, ?, ?)",
                (q, a, b, c_op, d, correct)
            )
            messagebox.showinfo("Thành công", "Câu hỏi đã được lưu!")
        conn.commit()
        conn.close()

        self.refresh_question_list()

    def delete_selected_question(self):
        if self.editing_id is None:
            messagebox.showerror("Lỗi", "Chọn câu hỏi để xóa trước!")
            return

        confirm = messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn xóa câu hỏi ID {self.editing_id}?")
        if not confirm:
            return

        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute("DELETE FROM questions WHERE id = ?", (self.editing_id,))
        conn.commit()
        conn.close()

        self.renumber_question_ids()
        messagebox.showinfo("Thành công", "Câu hỏi đã được xóa!")
        self.refresh_question_list()

    def show_questions(self):
        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute("SELECT id, question FROM questions")
        rows = c.fetchall()
        conn.close()

        if not rows:
            messagebox.showinfo("Danh sách", "Không có câu hỏi nào.")
            return

        list_win = Toplevel(self.master)
        list_win.title("Danh sách câu hỏi")
        list_win.geometry("600x400")

        scrollbar = Scrollbar(list_win)
        scrollbar.pack(side=RIGHT, fill=Y)

        listbox = Listbox(list_win, yscrollcommand=scrollbar.set, width=80, height=20)
        for row in rows:
            listbox.insert(END, f"ID: {row[0]} - {row[1][:50]}...")
        listbox.pack(side=LEFT, fill=BOTH)

        scrollbar.config(command=listbox.yview)

        def on_select(event):
            selection = listbox.curselection()
            if selection:
                index = selection[0]
                q_id = rows[index][0]
                # Load question
                conn = sqlite3.connect(self.DB_PATH)
                c = conn.cursor()
                c.execute("SELECT * FROM questions WHERE id = ?", (q_id,))
                row = c.fetchone()
                conn.close()
                if row:
                    self.entry_question.delete("1.0", END)
                    self.entry_question.insert("1.0", row[1])
                    self.entry_a.delete(0, END)
                    self.entry_a.insert(0, row[2])
                    self.entry_b.delete(0, END)
                    self.entry_b.insert(0, row[3])
                    self.entry_c.delete(0, END)
                    self.entry_c.insert(0, row[4])
                    self.entry_d.delete(0, END)
                    self.entry_d.insert(0, row[5])
                    correct_letter = row[6].upper()
                    self.selected_correct.set(correct_letter)
                    # Cập nhật màu của buttons
                    for letter in ["A", "B", "C", "D"]:
                        if letter == correct_letter:
                            self.correct_buttons[letter].config(bg="#27AE60", fg="white")
                        else:
                            self.correct_buttons[letter].config(bg="#95A5A6", fg="white")
                    self.editing_id = q_id
                    list_win.destroy()

        listbox.bind('<Double-1>', on_select)

    def delete_all_questions(self):
        confirm = messagebox.askyesno("Xác nhận", "Bạn có chắc muốn xóa toàn bộ các câu hỏi có trong đề thi này? Hành động này không thể hoàn tác!")
        if not confirm:
            return

        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute("DROP TABLE IF EXISTS questions")
        # Recreate empty table
        c.execute('''
            CREATE TABLE questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct TEXT NOT NULL
            )
        ''')
        conn.commit()
        conn.close()

        messagebox.showinfo("Thành công", "Đã xóa toàn bộ câu hỏi trong bộ đề thi này!")

        self.refresh_question_list()

    def refresh_question_list(self):
        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        c.execute("SELECT id, question FROM questions ORDER BY id")
        questions = c.fetchall()
        conn.close()
        for qid, qtext in questions:
            self.question_listbox.insert(END, f"{qid}: {qtext[:50]}...")
        if questions:
            if self.current_question_index >= len(questions):
                self.current_question_index = len(questions) - 1
            self.question_listbox.selection_set(self.current_question_index)
            self.load_selected_question()
        else:
            self.current_question_index = -1
        self.update_nav_buttons()

    def load_selected_question(self, event=None):
        selection = self.question_listbox.curselection()
        if selection:
            index = selection[0]
            self.current_question_index = index
            q_id = int(self.question_listbox.get(index).split(':')[0])
            # Load question details (assuming we have access to entry fields, but they are local)
            # This is tricky because entry_question etc. are local to open_question_input_window
            # We need to make them instance variables or find another way
            # For now, perhaps skip loading here, or modify structure
            # Actually, since load_selected_question is called from bind, and fields are in the same window, but to access them, we need to store references
            # Let's modify to store references to entries
            # Wait, better to move the loading logic inside the window function, but since it's bound, perhaps pass the entries
            # To simplify, let's make the entries instance variables
            # But since it's a new window each time, perhaps not
            # The show_questions has the loading logic, we can copy it
            # But to avoid duplication, let's define a method to load question by id
            self.load_question_by_id(q_id)
            self.update_nav_buttons()

    def renumber_question_ids(self):
        if self.DB_PATH is None:
            return
        
        conn = sqlite3.connect(self.DB_PATH)
        c = conn.cursor()
        
        # Tạo bảng tạm với dữ liệu
        c.execute("CREATE TABLE temp_questions AS SELECT * FROM questions ORDER BY id")
        
        # Xóa bảng cũ
        c.execute("DROP TABLE questions")
        
        # Tạo lại bảng với ID mới
        c.execute('''
            CREATE TABLE questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                option_a TEXT NOT NULL,
                option_b TEXT NOT NULL,
                option_c TEXT NOT NULL,
                option_d TEXT NOT NULL,
                correct TEXT NOT NULL
            )
        ''')
        
        # Chèn lại dữ liệu từ bảng tạm, ID sẽ tự động tăng từ 1
        c.execute("INSERT INTO questions (question, option_a, option_b, option_c, option_d, correct) SELECT question, option_a, option_b, option_c, option_d, correct FROM temp_questions")
        
        # Xóa bảng tạm
        c.execute("DROP TABLE temp_questions")
        
        conn.commit()
        conn.close()

    def _parse_questions_from_file(self, path):
        ext = Path(path).suffix.lower()

        def normalize_row(d):
            # Ensure keys exist and return dict with expected fields
            q = d.get("question") or d.get("Question") or d.get("question_text")
            a = d.get("option_a") or d.get("a") or d.get("A")
            b = d.get("option_b") or d.get("b") or d.get("B")
            c = d.get("option_c") or d.get("c") or d.get("C")
            dopt = d.get("option_d") or d.get("d") or d.get("D")
            correct = d.get("correct") or d.get("answer") or d.get("Correct")
            return {
                "question": str(q).strip() if q is not None else "",
                "option_a": str(a).strip() if a is not None else "",
                "option_b": str(b).strip() if b is not None else "",
                "option_c": str(c).strip() if c is not None else "",
                "option_d": str(dopt).strip() if dopt is not None else "",
                "correct": str(correct).strip().upper() if correct is not None else ""
            }

        rows = []

        if ext == ".json":
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    # maybe questions under key
                    # try common keys
                    for key in ("questions", "data", "items"):
                        if key in data and isinstance(data[key], list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    raise ValueError("JSON phải chứa một mảng các câu hỏi")
                for item in data:
                    if isinstance(item, dict):
                        rows.append(normalize_row(item))

        elif ext == ".csv":
            with open(path, newline="", encoding="utf-8") as csvfile:
                reader = csv.DictReader(csvfile)
                for item in reader:
                    rows.append(normalize_row(item))

        elif ext == ".xlsx":
            try:
                from openpyxl import load_workbook
            except Exception:
                raise RuntimeError("openpyxl chưa được cài đặt. Cài bằng 'pip install openpyxl' để hỗ trợ .xlsx")

            wb = load_workbook(path, read_only=True)
            sheet = wb[wb.sheetnames[0]]
            header = []
            for i, row in enumerate(sheet.iter_rows(values_only=True)):
                if i == 0:
                    header = [str(x).strip() if x is not None else "" for x in row]
                    continue
                item = {header[j]: row[j] for j in range(len(header)) if header[j]}
                rows.append(normalize_row(item))

        else:
            raise ValueError("Định dạng file không được hỗ trợ. Vui lòng dùng json/csv/xlsx")

        # filter out invalid rows
        filtered = [r for r in rows if r["question"]]
        return filtered

    def _create_db_from_questions(self, questions, dest_db_path):
        conn = sqlite3.connect(dest_db_path)
        c = conn.cursor()
        c.execute("DROP TABLE IF EXISTS questions")
        c.execute("""
            CREATE TABLE questions(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT,
                option_a TEXT,
                option_b TEXT,
                option_c TEXT,
                option_d TEXT,
                correct TEXT
            )
        """)

        for q in questions:
            c.execute(
                "INSERT INTO questions(question, option_a, option_b, option_c, option_d, correct) VALUES (?, ?, ?, ?, ?, ?)",
                (q["question"], q["option_a"], q["option_b"], q["option_c"], q["option_d"], q["correct"])
            )

        conn.commit()
        conn.close()

    # ================================
    # MỞ QUIZ
    # ================================
    def open_quiz_window(self, db_path, expected_time=None):

        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT * FROM questions")
        rows = cur.fetchall()
        cols = [desc[0] for desc in cur.description]
        conn.close()

        # Kiểm tra xem có câu hỏi không
        if not rows:
            messagebox.showerror("Lỗi", "Bộ đề thi này không có câu hỏi. Vui lòng thêm câu hỏi trước.")
            return

        self.question_data = rows
        self.cols = cols
        # exam name from folder
        try:
            self.exam_name = Path(db_path).parent.name
        except Exception:
            self.exam_name = "Bài kiểm tra"

        # reset user answers
        self.user_answers = {}

        if "correct" not in cols:
            messagebox.showerror("Lỗi", "Database thiếu cột 'correct'")
            return

        self.answer_col_index = cols.index("correct")

        self.current_q = 0
        self.correct_count = 0
        self.start_time = datetime.now()
        self.quiz_submitted = False  # Initialize flag để theo dõi trạng thái nộp bài

        self.quiz_win = Toplevel(self.master)
        self.quiz_win.title("Làm bài trắc nghiệm")
        self.quiz_win.geometry("1100x750")
        self.quiz_win.configure(bg="#f5f7fa")

        # ===== HEADER SECTION =====
        header_frame = Frame(self.quiz_win, bg="#4A90E2", height=100)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)

        # Exam name
        Label(header_frame, text=f"📝 {getattr(self, 'exam_name', 'Bài Kiểm Tra')}", 
              font=("Arial", 18, "bold"), bg="#4A90E2", fg="white").pack(anchor=W, padx=20, pady=(10, 5))

        # Student info and timer in same row
        info_frame = Frame(header_frame, bg="#4A90E2")
        info_frame.pack(fill=X, padx=20, pady=(0, 10))

        Label(info_frame, text=f"👤 Người làm: {self.logged_in_user}", 
              font=("Arial", 11), bg="#4A90E2", fg="white").pack(side=LEFT, padx=(0, 40))

        Label(info_frame, text=f"📋 Tổng câu: {len(self.question_data)}", 
              font=("Arial", 11), bg="#4A90E2", fg="white").pack(side=LEFT, padx=(0, 40))

        # Timer
        self.expected_time = expected_time
        self.remaining_time = expected_time * 60 if expected_time else None
        self.timer_label = Label(info_frame, text="⏱️ 00:00", 
                                font=("Arial", 12, "bold"), bg="#4A90E2", fg="#FFD700")
        self.timer_label.pack(side=RIGHT)
        if self.remaining_time:
            self.update_timer()

        # ===== PROGRESS SECTION =====
        progress_frame = Frame(self.quiz_win, bg="#f5f7fa", height=50)
        progress_frame.pack(fill=X, padx=15, pady=(10, 5))

        progress_info = Frame(progress_frame, bg="#f5f7fa")
        progress_info.pack(fill=X)

        self.progress_label = Label(progress_info, text="Câu 1/10", 
                                    font=("Arial", 10, "bold"), bg="#f5f7fa", fg="#2C3E50")
        self.progress_label.pack(side=LEFT)

        self.answered_label = Label(progress_info, text="Đã trả lời: 0/10", 
                                    font=("Arial", 10), bg="#f5f7fa", fg="#7f8c8d")
        self.answered_label.pack(side=RIGHT)

        # Progress bar
        progress_canvas = Canvas(progress_frame, height=8, bg="#e0e0e0", highlightthickness=0)
        progress_canvas.pack(fill=X, pady=(5, 0))

        self.progress_rect = progress_canvas.create_rectangle(0, 0, 0, 8, fill="#4A90E2", outline="")
        self.progress_canvas = progress_canvas

        # ===== QUESTION SECTION =====
        question_frame = Frame(self.quiz_win, bg="white", relief=SOLID, bd=1)
        question_frame.pack(fill=BOTH, expand=False, padx=15, pady=15)

        self.question_label = Label(question_frame, text="", font=("Arial", 14, "bold"), 
                                   wraplength=1050, justify=LEFT, bg="white", fg="#2C3E50")
        self.question_label.pack(fill=X, padx=20, pady=(20, 15))

        # ===== ANSWERS SECTION =====
        answers_frame = LabelFrame(self.quiz_win, text="🎯 Chọn đáp án:", 
                                  font=("Arial", 14, "bold"), bg="#f5f7fa", fg="#2C3E50", 
                                  relief=RIDGE, bd=2, padx=10, pady=10)
        answers_frame.pack(fill=BOTH, expand=True, padx=15, pady=10)

        self.answer_var = StringVar()
        self.answer_vars = [IntVar() for _ in range(4)]
        self.check_buttons = []
        self.option_labels = ["A", "B", "C", "D"]

        def on_check(idx):
            if self.answer_vars[idx].get():
                self.answer_var.set(str(idx))
                for j in range(4):
                    if j != idx:
                        self.answer_vars[j].set(0)
            else:
                self.answer_var.set("")

        for i in range(4):
            option_frame = Frame(answers_frame, bg="white", relief=SOLID, bd=1, height=50)
            option_frame.pack(fill=X, pady=8)
            option_frame.pack_propagate(False)

            cb = Checkbutton(option_frame, text="", variable=self.answer_vars[i],
                           command=lambda idx=i: on_check(idx), font=("Arial", 11),
                           anchor="w", bg="white", fg="#2C3E50", activebackground="#e8eef7",
                           activeforeground="#4A90E2", padx=10, pady=8, selectcolor="white")
            cb.pack(fill=BOTH, expand=True)
            self.check_buttons.append(cb)

        # ===== NAVIGATION SECTION =====
        nav_frame = Frame(self.quiz_win, bg="#f5f7fa")
        nav_frame.pack(fill=X, padx=15, pady=(0, 15))

        self.prev_btn = Button(nav_frame, text="⬅️  Trước", command=self.prev_question, 
                              width=15, font=("Arial", 11, "bold"), bg="#95A5A6", 
                              fg="white", relief=RAISED, bd=2, activebackground="#7f8c8d")
        self.prev_btn.pack(side=LEFT, padx=5)

        self.next_btn = Button(nav_frame, text="Tiếp theo  ➡️", command=self.next_question, 
                              width=15, font=("Arial", 11, "bold"), bg="#95A5A6", 
                              fg="white", relief=RAISED, bd=2, activebackground="#7f8c8d")
        self.next_btn.pack(side=LEFT, padx=5)

        self.submit_btn = Button(nav_frame, text="✓ Nộp bài", command=self.submit_quiz, 
                                width=15, font=("Arial", 11, "bold"), bg="#27AE60", 
                                fg="white", relief=RAISED, bd=2, activebackground="#229954")
        self.submit_btn.pack(side=RIGHT, padx=5)

        self.load_question()

    # ================================
    # PREV CÂU
    # ================================
    def prev_question(self):
        # Lưu đáp án hiện tại
        self.save_current_answer()
        if self.current_q > 0:
            self.current_q -= 1
            self.load_question()
    
    def load_question(self):
        row = self.question_data[self.current_q]

        q_index = self.cols.index("question")
        q_text = row[q_index]

        # Update progress label
        self.progress_label.config(text=f"Câu {self.current_q + 1}/{len(self.question_data)}")
        
        # Update progress bar
        progress_percent = ((self.current_q + 1) / len(self.question_data)) * 100
        canvas_width = self.progress_canvas.winfo_width()
        if canvas_width > 1:
            rect_width = (progress_percent / 100) * canvas_width
            self.progress_canvas.coords(self.progress_rect, 0, 0, rect_width, 8)

        # Update answered count
        answered_count = len([i for i in range(len(self.question_data)) 
                            if self.user_answers.get(i) and self.user_answers.get(i) != ""])
        self.answered_label.config(text=f"Đã trả lời: {answered_count}/{len(self.question_data)}")

        self.question_label.config(text=f"Câu {self.current_q + 1}: {q_text}")

        opts = [
            row[self.cols.index("option_a")],
            row[self.cols.index("option_b")],
            row[self.cols.index("option_c")],
            row[self.cols.index("option_d")],
        ]

        for i, cb in enumerate(self.check_buttons):
            cb.config(text=opts[i])

        # Khôi phục đáp án nếu người dùng đã chọn trước đó
        saved = self.user_answers.get(self.current_q)
        if saved is not None and saved != "":
            self.answer_var.set(str(saved))
            for i in range(4):
                self.answer_vars[i].set(1 if saved == str(i) else 0)
        else:
            self.answer_var.set("")
            for i in range(4):
                self.answer_vars[i].set(0)

        # Update button states
        self.prev_btn.config(state=NORMAL if self.current_q > 0 else DISABLED)
        self.next_btn.config(state=NORMAL if self.current_q < len(self.question_data) - 1 else DISABLED)
        self.submit_btn.config(state=NORMAL)

    # ================================
    # NEXT CÂU
    # ================================
    def next_question(self):
        # Lưu đáp án hiện tại (nếu có)
        self.save_current_answer()
        if self.current_q < len(self.question_data) - 1:
            self.current_q += 1
            self.load_question()
        else:
            messagebox.showinfo("Thông báo", "Đã hoàn thành tất cả câu hỏi. Nhấn 'Nộp bài' để xem kết quả.")

    # ================================
    # NỘP BÀI
    # ================================
    def submit_quiz(self):
        # Đánh dấu quiz đã nộp - PHẢI ĐẶT ĐẦU TIÊN
        self.quiz_submitted = True
        
        # Disable toàn bộ buttons để ngăn tương tác thêm
        self.prev_btn.config(state=DISABLED)
        self.next_btn.config(state=DISABLED)
        self.submit_btn.config(state=DISABLED)
        
        # Disable toàn bộ checkbuttons (đáp án)
        for cb in self.check_buttons:
            cb.config(state=DISABLED)
        
        # Lưu đáp án hiện tại trước khi nộp
        self.save_current_answer()
        
        # Kiểm tra hoàn thành
        completed_questions = [i for i in range(len(self.question_data)) if self.user_answers.get(i) and self.user_answers.get(i) != ""]
        if len(completed_questions) < len(self.question_data):
            missing = [i+1 for i in range(len(self.question_data)) if not (self.user_answers.get(i) and self.user_answers.get(i) != "")]
            msg = f"Bạn chưa hoàn thành bài quiz. Còn thiếu đáp án cho câu: {', '.join(map(str, missing))}.\nBạn có muốn nộp bài không?"
            if not messagebox.askyesno("Xác nhận", msg):
                # Nếu hủy nộp bài, re-enable buttons
                self.quiz_submitted = False
                self.prev_btn.config(state=NORMAL if self.current_q > 0 else DISABLED)
                self.next_btn.config(state=NORMAL if self.current_q < len(self.question_data) - 1 else DISABLED)
                self.submit_btn.config(state=NORMAL)
                for cb in self.check_buttons:
                    cb.config(state=NORMAL)
                return
        
        # Tính điểm dựa trên đáp án người dùng
        total = len(self.question_data)
        correct = 0
        details = []
        for idx, row in enumerate(self.question_data):
            q_text = row[self.cols.index("question")]
            opts = [row[self.cols.index("option_a")], row[self.cols.index("option_b")], row[self.cols.index("option_c")], row[self.cols.index("option_d")]]
            
            # Chuyển đổi correct - có thể là số (0,1,2,3) hoặc chữ cái (A,B,C,D)
            correct_raw = str(row[self.answer_col_index]).strip().upper()
            
            # Nếu là chữ cái, giữ nguyên; nếu là số, convert thành chữ cái
            if correct_raw in ["A", "B", "C", "D"]:
                correct_letter = correct_raw
            else:
                try:
                    correct_idx = int(correct_raw)
                    correct_letter = ["A", "B", "C", "D"][correct_idx] if 0 <= correct_idx < 4 else ""
                except Exception:
                    correct_letter = ""
            
            user_sel = self.user_answers.get(idx)
            if user_sel is None or user_sel == "":
                user_letter = ""
                user_text = "(Không chọn)"
            else:
                try:
                    sel_i = int(user_sel)
                    user_letter = ["A", "B", "C", "D"][sel_i]
                    user_text = opts[sel_i]
                except Exception:
                    user_letter = ""
                    user_text = "(Không chọn)"
            is_corr = 1 if user_letter == correct_letter else 0
            if is_corr:
                correct += 1
            # correct_text lookup
            try:
                corr_text = opts[["A","B","C","D"].index(correct_letter)] if correct_letter in ["A","B","C","D"] else ""
            except Exception:
                corr_text = ""
            details.append({
                "question": q_text,
                "user_letter": user_letter,
                "user_text": user_text,
                "correct_letter": correct_letter,
                "correct_text": corr_text,
                "is_correct": is_corr
            })

        # Tính thời gian hoàn thành
        end_time = datetime.now()
        duration = end_time - self.start_time
        total_seconds = int(duration.total_seconds())
        duration_str = f"{total_seconds // 3600:02d}:{(total_seconds % 3600) // 60:02d}:{total_seconds % 60:02d}"

        # Kiểm tra xem đã hoàn thành đủ câu hỏi không
        is_fully_completed = len(completed_questions) == len(self.question_data)
        
        # Chỉ tính độ chính xác nếu đã hoàn thành đủ tất cả câu
        if is_fully_completed:
            accuracy = correct / total if total > 0 else 0
            score = accuracy * 100
        else:
            accuracy = 0
            score = 0

        # Lưu lịch sử tóm tắt
        username = self.logged_in_user
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        c.execute("INSERT INTO history(username, total, correct, wrong, timestamp, duration, score) VALUES (?, ?, ?, ?, ?, ?, ?)",
              (username, total, correct, total - correct, ts, duration_str, score))
        conn.commit()

        # Update user stats
        c.execute("INSERT OR IGNORE INTO user_stats (username) VALUES (?)", (username,))
        
        # Get current stats
        c.execute("SELECT streak_days, perfect_streak, last_quiz_date, personal_record FROM user_stats WHERE username = ?", (username,))
        current_stats = c.fetchone()
        current_streak, current_perfect, last_date, personal_record = current_stats if current_stats else (0, 0, None, 0)
        
        # Calculate new values
        today = datetime.now().date().isoformat()
        new_streak = current_streak + 1 if last_date == today else 1
        new_perfect = current_perfect + 1 if (accuracy == 1.0 and is_fully_completed) else 0
        
        # Update stats - chỉ tính XP nếu hoàn thành
        xp_gain = (correct * 10) if is_fully_completed else 0
        
        # Update stats
        c.execute("""
            UPDATE user_stats SET 
                xp = xp + ?, 
                total_correct = total_correct + ?, 
                total_quizzes = total_quizzes + 1,
                streak_days = ?,
                perfect_streak = ?,
                last_quiz_date = ?
            WHERE username = ?
        """, (xp_gain, correct, new_streak, new_perfect, today, username))
        conn.commit()

        conn.close()

        # Update progress bar in main window
        self.update_progress_bar()

        # Check goals completion (chỉ nếu hoàn thành)
        if is_fully_completed:
            self.check_goals_completion(username)
            # Check record (chỉ nếu hoàn thành)
            self.check_new_record(score)

        # Cleanup hoàn toàn: Dừng toàn bộ tài nguyên
        # 2. Đóng toàn bộ OpenCV windows
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        
        # 3. Đóng quiz window
        try:
            self.quiz_win.destroy()
        except Exception:
            pass

        # Hiển thị cửa sổ kết quả chi tiết
        self.show_result_window(details, total, correct, total_seconds, score)

    def save_current_answer(self):
        # Lưu lựa chọn hiện tại (dạng chỉ số chuỗi '0'..'3' hoặc empty)
        try:
            if self.answer_var is None:
                return
            val = self.answer_var.get()
            if val is None:
                val = ""
            self.user_answers[self.current_q] = val
        except Exception:
            pass

    def show_result_window(self, details, total, correct, elapsed_seconds, score):
        win = Toplevel(self.master)
        win.title("Kết quả chi tiết")
        win.geometry("1200x800")
        win.configure(bg="#f5f7fa")

        # ===== HEADER SECTION =====
        header_frame = Frame(win, bg="#27AE60", height=120)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)

        Label(header_frame, text="🎉 ĐÃ HOÀN THÀNH XONG BÀI QUIZ", 
              font=("Arial", 20, "bold"), bg="#27AE60", fg="white").pack(pady=(15, 5))

        # Stats row 1
        stats_row1 = Frame(header_frame, bg="#27AE60")
        stats_row1.pack(fill=X, padx=20, pady=5)

        Label(stats_row1, text=f"📚 Đề thi: {getattr(self, 'exam_name', 'Bài kiểm tra')}", 
              font=("Arial", 12), bg="#27AE60", fg="white").pack(side=LEFT, padx=(0, 60))

        Label(stats_row1, text=f"👤 Người làm: {self.logged_in_user}", 
              font=("Arial", 12), bg="#27AE60", fg="white").pack(side=LEFT, padx=(0, 60))

        completed = len([d for d in details if d['user_letter']])
        total_questions = len(details)
        
        Label(stats_row1, text=f"✓ Hoàn thành: {completed}/{total_questions} câu", 
              font=("Arial", 12, "bold"), bg="#27AE60", fg="#FFD700").pack(side=RIGHT)

        # Stats row 2
        stats_row2 = Frame(header_frame, bg="#27AE60")
        stats_row2.pack(fill=X, padx=20, pady=(0, 10))

        mins, secs = divmod(elapsed_seconds, 60)
        hours, mins = divmod(mins, 60)

        Label(stats_row2, text=f"⏱️ Thời gian: {hours:02d}:{mins:02d}:{secs:02d}", 
              font=("Arial", 12), bg="#27AE60", fg="white").pack(side=LEFT, padx=(0, 60))

        Label(stats_row2, text=f"📊 Điểm số: {correct}/{total}", 
              font=("Arial", 12, "bold"), bg="#27AE60", fg="#FFD700").pack(side=LEFT, padx=(0, 60))

        # ===== SUMMARY CARDS SECTION =====
        cards_frame = Frame(win, bg="#f5f7fa")
        cards_frame.pack(fill=X, padx=15, pady=15)

        # Kiểm tra xem đã hoàn thành đủ câu không
        is_fully_completed = (completed == total_questions)

        # Card 1: Accuracy
        card1 = LabelFrame(cards_frame, text="📈 Độ Chính Xác", font=("Arial", 11, "bold"), 
                          bg="white", fg="#2C3E50", relief=SOLID, bd=1, padx=15, pady=10)
        card1.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 10))

        if is_fully_completed:
            accuracy_percent = (correct / completed * 100) if completed > 0 else 0
            Label(card1, text=f"{accuracy_percent:.1f}%", font=("Arial", 20, "bold"), 
                  bg="white", fg="#27AE60").pack()
            Label(card1, text=f"{correct}/{completed} câu đúng", font=("Arial", 10), 
                  bg="white", fg="#7f8c8d").pack()
        else:
            Label(card1, text="Chưa hoàn thành", font=("Arial", 14, "bold"), 
                  bg="white", fg="#E74C3C").pack()
            Label(card1, text=f"Hoàn thành: {completed}/{total_questions} câu", font=("Arial", 10), 
                  bg="white", fg="#7f8c8d").pack()

        # Card 2: Time per question
        time_per_q = elapsed_seconds / total_questions if total_questions > 0 else 0
        card2 = LabelFrame(cards_frame, text="⏱️ Thời Gian/Câu", font=("Arial", 11, "bold"), 
                          bg="white", fg="#2C3E50", relief=SOLID, bd=1, padx=15, pady=10)
        card2.pack(side=LEFT, fill=BOTH, expand=True, padx=(10, 0))

        Label(card2, text=f"{time_per_q:.1f}s", font=("Arial", 20, "bold"), 
              bg="white", fg="#4A90E2").pack()
        Label(card2, text="giây/câu", font=("Arial", 10), 
              bg="white", fg="#7f8c8d").pack()


        # ===== DETAILS TABLE SECTION =====
        details_label = Label(win, text="📋 Chi Tiết Từng Câu", font=("Arial", 12, "bold"), 
                             bg="#f5f7fa", fg="#2C3E50")
        details_label.pack(fill=X, padx=15, pady=(15, 10))

        # Create treeview with styled scrollbar
        tree_frame = Frame(win, bg="#f5f7fa")
        tree_frame.pack(fill=BOTH, expand=True, padx=15, pady=(0, 15))

        cols = ("no", "question", "user", "correct", "result")
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=15)
        
        tree.heading("no", text="#")
        tree.heading("question", text="Câu Hỏi")
        tree.heading("user", text="Đáp Án Của Bạn")
        tree.heading("correct", text="Đáp Án Đúng")
        tree.heading("result", text="Kết Quả")

        tree.column("no", width=40, anchor=CENTER)
        tree.column("question", width=550)
        tree.column("user", width=180)
        tree.column("correct", width=180)
        tree.column("result", width=80, anchor=CENTER)

        # Configure treeview style
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Treeview', font=("Arial", 10), rowheight=25, background="white", 
                       fieldbackground="white", foreground="#2C3E50")
        style.configure('Treeview.Heading', font=("Arial", 10, "bold"), background="#4A90E2", 
                       foreground="white")
        style.map('Treeview', background=[('selected', '#4A90E2')])

        vsb = Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        
        vsb.pack(side=RIGHT, fill=Y)
        tree.pack(fill=BOTH, expand=True)

        for i, d in enumerate(details, start=1):
            user_disp = (d['user_letter'] + ' - ' + d['user_text']) if d['user_letter'] else "⊘ " + d['user_text']
            correct_disp = (d['correct_letter'] + ' - ' + d['correct_text']) if d['correct_letter'] else d['correct_text']
            res = '✓ Đúng' if d['is_correct'] else '✗ Sai'
            
            tag = 'correct' if d['is_correct'] else 'wrong'
            tree.insert('', END, values=(i, d['question'], user_disp, correct_disp, res), tags=(tag,))

        # Configure row colors
        tree.tag_configure('correct', background='#d4edda', foreground='#155724')
        tree.tag_configure('wrong', background='#f8d7da', foreground='#721c24')

        # ===== BUTTON SECTION =====
        btn_frame = Frame(win, bg="#f5f7fa")
        btn_frame.pack(fill=X, padx=15, pady=15)

        Button(btn_frame, text="🏠 Về Trang Chính", command=lambda: [win.destroy()], 
               width=20, font=("Arial", 11, "bold"), bg="#4A90E2", fg="white", 
               relief=RAISED, bd=2, activebackground="#357ABD").pack(side=LEFT, padx=5)

        Button(btn_frame, text="💾 Tải Lại Đề Thi", command=lambda: [win.destroy()], 
               width=20, font=("Arial", 11, "bold"), bg="#95A5A6", fg="white", 
               relief=RAISED, bd=2, activebackground="#7f8c8d").pack(side=LEFT, padx=5)

        Button(btn_frame, text="❌ Đóng", command=win.destroy, 
               width=15, font=("Arial", 11, "bold"), bg="#E74C3C", fg="white", 
               relief=RAISED, bd=2, activebackground="#C0392B").pack(side=RIGHT, padx=5)

    def check_goals_completion(self, username):
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM history WHERE username = ?", (username,))
        total_done = c.fetchone()[0]
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        c.execute("SELECT * FROM goals WHERE username = ? AND deadline >= ? AND num_quizzes <= ? AND completed = 0", (username, now_str, total_done))
        goals = c.fetchall()
        for goal in goals:
            # Bỏ gửi email
            c.execute("UPDATE goals SET completed = 1 WHERE id = ?", (goal[0],))
        conn.commit()
        conn.close()

    def check_new_record(self, score):
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        c.execute("SELECT personal_record FROM user_stats WHERE username = ?", (self.logged_in_user,))
        current_record = c.fetchone()[0] or 0

        if score > current_record:
            # Update personal record
            c.execute("UPDATE user_stats SET personal_record = ? WHERE username = ?", (score, self.logged_in_user))
            conn.commit()
            # New record!
            messagebox.showinfo("Kỷ lục mới!", f"Chúc mừng! Bạn đã đạt kỷ lục điểm thành tích mới: {score:.2f}")
            try:
                winsound.Beep(800, 500)  # Beep sound
                winsound.Beep(1000, 500)  # Higher beep
            except:
                pass  # Ignore if winsound not available
        conn.close()

    # ================================
    # ĐẶT MỤC TIÊU
    # ================================
    def open_set_goal_window(self):
        if self.logged_in_user is None:
            messagebox.showerror("Lỗi", "Vui lòng đăng nhập trước!")
            return

        win = Toplevel(self.master)
        win.title("Thiết lập mục tiêu học tập")
        win.geometry("700x580")
        win.resizable(False, False)

        # Header
        header_frame = Frame(win, bg="#e67e22", height=70)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)
        
        Label(header_frame, text="🎯 THIẾT LẬP MỤC TIÊU HỌC TẬP", font=("Arial", 17, "bold"), bg="#e67e22", fg="white").pack(pady=(12, 3))
        Label(header_frame, text="Đặt mục tiêu để thúc đẩy bản thân học tập hiệu quả hơn", font=("Arial", 10), bg="#e67e22", fg="#ecf0f1").pack(pady=(0, 8))

        # Content frame
        content_frame = Frame(win, bg="#f8f9fa")
        content_frame.pack(fill=BOTH, expand=True, padx=15, pady=15)

        # Frame đặt mục tiêu
        set_frame = LabelFrame(win, text="📝 ĐẶT MỤC TIÊU MỚI", padx=15, pady=15, bg="#ecf0f1", fg="#2c3e50", 
                              font=("Arial", 11, "bold"), relief=RIDGE, bd=1)
        set_frame.pack(fill=X, padx=15, pady=(0, 15))

        Label(set_frame, text="📚 Số bài quiz cần hoàn thành:", font=("Arial", 10), bg="#ecf0f1", fg="#2c3e50").grid(row=0, column=0, sticky=W, pady=10)
        num_entry = Entry(set_frame, width=25, font=("Arial", 10), relief=SOLID, bd=1)
        num_entry.grid(row=0, column=1, padx=15, pady=10)

        Label(set_frame, text="📅 Thời hạn (YYYY-MM-DD HH:MM):", font=("Arial", 10), bg="#ecf0f1", fg="#2c3e50").grid(row=1, column=0, sticky=W, pady=10)
        deadline_entry = Entry(set_frame, width=25, font=("Arial", 10), relief=SOLID, bd=1)
        deadline_entry.grid(row=1, column=1, padx=15, pady=10)

        def save_goal():
            try:
                num = int(num_entry.get())
                deadline_str = deadline_entry.get()
                datetime.strptime(deadline_str, "%Y-%m-%d %H:%M")  # validate
                conn = sqlite3.connect(HISTORY_DB)
                c = conn.cursor()
                c.execute("INSERT INTO goals (username, num_quizzes, deadline, email) VALUES (?, ?, ?, ?)", (self.logged_in_user, num, deadline_str, None))
                conn.commit()
                conn.close()
                messagebox.showinfo("Thành công", "Mục tiêu đã được đặt!")
                load_goals()
                num_entry.delete(0, END)
                deadline_entry.delete(0, END)
            except ValueError:
                messagebox.showerror("Lỗi", "Dữ liệu không hợp lệ!")

        btn_frame = Frame(set_frame, bg="#ecf0f1")
        btn_frame.grid(row=2, column=0, columnspan=2, pady=15)
        
        Button(btn_frame, text="✓ Lưu mục tiêu", command=save_goal, bg="#27ae60", fg="white",
               font=("Arial", 10, "bold"), padx=20, pady=10, relief=FLAT, cursor="hand2",
               activebackground="#229954", activeforeground="white").pack(side=LEFT, padx=5)
        
        Button(btn_frame, text="✕ Hủy", command=lambda: num_entry.delete(0, END) or deadline_entry.delete(0, END), bg="#95a5a6", fg="white",
               font=("Arial", 10), padx=15, pady=10, relief=FLAT, cursor="hand2",
               activebackground="#7f8c8d", activeforeground="white").pack(side=LEFT, padx=5)

        # Frame hiển thị mục tiêu
        view_frame = LabelFrame(win, text="✅ MỤC TIÊU ĐÃ ĐẶT", padx=15, pady=15, bg="#ecf0f1", fg="#2c3e50",
                               font=("Arial", 11, "bold"), relief=RIDGE, bd=1)
        view_frame.pack(fill=BOTH, expand=True, padx=15, pady=(0, 15))

        cols = ("id", "num_quizzes", "deadline", "completed")
        tree = ttk.Treeview(view_frame, columns=cols, show="headings", height=10)
        tree.heading("id", text="ID")
        tree.heading("num_quizzes", text="📚 Số bài cần hoàn thành")
        tree.heading("deadline", text="⏰ Thời hạn")
        tree.heading("completed", text="✓ Trạng thái")

        tree.column("id", width=50, anchor=CENTER)
        tree.column("num_quizzes", width=150, anchor=CENTER)
        tree.column("deadline", width=180, anchor=W)
        tree.column("completed", width=120, anchor=CENTER)

        scrollbar_tree = ttk.Scrollbar(view_frame, orient=VERTICAL, command=tree.yview)
        tree.configure(yscroll=scrollbar_tree.set)

        tree.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar_tree.pack(side=RIGHT, fill=Y)

        def load_goals():
            for i in tree.get_children():
                tree.delete(i)
            conn = sqlite3.connect(HISTORY_DB)
            c = conn.cursor()
            c.execute("SELECT id, num_quizzes, deadline, completed FROM goals WHERE username = ? ORDER BY id ASC", (self.logged_in_user,))
            rows = c.fetchall()
            conn.close()
            for row in rows:
                status = "✅ Hoàn thành" if row[3] else "⏳ Chưa hoàn thành"
                tree.insert("", END, values=(row[0], row[1], row[2], status))

        load_goals()

        # Action buttons
        btn_action_frame = Frame(view_frame, bg="#ecf0f1")
        btn_action_frame.pack(fill=X, padx=0, pady=(10, 0))

        Button(btn_action_frame, text="↻ Làm mới", command=load_goals, bg="#3498db", fg="white",
               font=("Arial", 10, "bold"), padx=15, pady=8, relief=FLAT, cursor="hand2",
               activebackground="#2980b9", activeforeground="white").pack(side=LEFT, padx=5)

    def update_timer(self):
        # NGAY LẬP TỨC: Kiểm tra nếu quiz đã nộp thì dừng timer
        if self.quiz_submitted:
            return
        
        # Kiểm tra window còn tồn tại không
        try:
            if not self.quiz_win.winfo_exists():
                return
        except Exception:
            return
        
        if self.remaining_time is None:
            return

        if self.remaining_time <= 0:
            self.timer_label.config(text="Đã vượt quá thời gian dự kiến", fg="orange")
            return

        minutes = self.remaining_time // 60
        seconds = self.remaining_time % 60
        self.timer_label.config(text=f"Thời gian: {minutes:02d}:{seconds:02d}")
        self.remaining_time -= 1
        self.quiz_win.after(1000, self.update_timer)

    # ================================
    # KẾT QUẢ + LƯU LỊCH SỬ
    # ================================
    # ================================
    # LỊCH SỬ (CÓ XÓA TỪNG DÒNG)
    # ================================
    def open_history_window(self):
        if self.logged_in_user is None:
            messagebox.showerror("Lỗi", "Vui lòng đăng nhập trước!")
            return

        win = Toplevel(self.master)
        win.title("Lịch sử bài đã làm")
        win.geometry("950x700")
        win.resizable(True, True)

        # Header
        header_frame = Frame(win, bg="#16a085", height=70)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)
        
        Label(header_frame, text="📜 LỊCH SỬ BÀI ĐÃ LÀM", font=("Arial", 18, "bold"), bg="#16a085", fg="white").pack(pady=(12, 3))
        Label(header_frame, text="Xem lại các bài quiz bạn đã hoàn thành", font=("Arial", 11), bg="#16a085", fg="#ecf0f1").pack(pady=(0, 8))

        # Filter frame
        filter_frame = LabelFrame(win, text="🔍 BỘ LỌC LỊCH SỬ", padx=12, pady=12, bg="#ecf0f1", fg="#2c3e50", 
                                 font=("Arial", 10, "bold"), relief=RIDGE, bd=1)
        filter_frame.pack(fill=X, padx=15, pady=10)

        # Loại lọc
        Label(filter_frame, text="📋 Loại lọc:", font=("Arial", 10), bg="#ecf0f1", fg="#2c3e50").grid(row=0, column=0, sticky=W, padx=5, pady=5)
        filter_type_var = StringVar(value="all")
        filter_type_combo = ttk.Combobox(filter_frame, textvariable=filter_type_var, values=["Tất cả", "Theo ngày"], state="readonly", width=18, font=("Arial", 10))
        filter_type_combo.grid(row=0, column=1, padx=5, pady=5)

        # Ngày cụ thể
        Label(filter_frame, text="📅 Ngày (YYYY-MM-DD):", font=("Arial", 10), bg="#ecf0f1", fg="#2c3e50").grid(row=1, column=0, sticky=W, padx=5, pady=5)
        date_entry = Entry(filter_frame, width=20, font=("Arial", 10), relief=SOLID, bd=1)
        date_entry.grid(row=1, column=1, padx=5, pady=5)
        date_entry.config(state=DISABLED)

        def update_filter_widgets():
            if filter_type_var.get() == "Theo ngày":
                date_entry.config(state=NORMAL)
            else:
                date_entry.config(state=DISABLED)

        filter_type_combo.bind("<<ComboboxSelected>>", lambda e: update_filter_widgets())

        # Nút áp dụng
        btn_frame = Frame(filter_frame, bg="#ecf0f1")
        btn_frame.grid(row=2, column=0, columnspan=2, pady=10, sticky=EW)

        apply_btn = Button(btn_frame, text="🔍 Áp dụng bộ lọc", command=lambda: load_history("Theo ngày" if filter_type_var.get() == "Theo ngày" else "all", date_entry.get() if filter_type_var.get() == "Theo ngày" else None),
                          bg="#16a085", fg="white", font=("Arial", 10, "bold"), padx=15, pady=8, relief=FLAT, cursor="hand2",
                          activebackground="#138d75", activeforeground="white")
        apply_btn.pack(side=LEFT, padx=5)

        reset_btn = Button(btn_frame, text="↻ Làm mới", command=lambda: load_history("all", None),
                          bg="#95a5a6", fg="white", font=("Arial", 10), padx=15, pady=8, relief=FLAT, cursor="hand2",
                          activebackground="#7f8c8d", activeforeground="white")
        reset_btn.pack(side=LEFT, padx=5)

        cols = ("id", "username", "total", "correct", "wrong", "datetime", "duration")
        
        # Treeview frame with scrollbar
        tree_frame = Frame(win, bg="white", relief=RIDGE, bd=1)
        tree_frame.pack(fill=BOTH, expand=True, padx=15, pady=10)
        
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=20)

        tree.heading("id", text="ID")
        tree.heading("username", text="👤 Người làm")
        tree.heading("total", text="📊 Tổng")
        tree.heading("correct", text="✅ Đúng")
        tree.heading("wrong", text="❌ Sai")
        tree.heading("datetime", text="📅 Thời gian hoàn thành")
        tree.heading("duration", text="⏱️ Tổng thời gian")

        tree.column("id", width=50, anchor=CENTER)
        tree.column("username", width=120, anchor=W)
        tree.column("total", width=70, anchor=CENTER)
        tree.column("correct", width=70, anchor=CENTER)
        tree.column("wrong", width=70, anchor=CENTER)
        tree.column("datetime", width=170, anchor=W)
        tree.column("duration", width=110, anchor=CENTER)

        scrollbar_tree = ttk.Scrollbar(tree_frame, orient=VERTICAL, command=tree.yview)
        tree.configure(yscroll=scrollbar_tree.set)

        tree.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar_tree.pack(side=RIGHT, fill=Y)

        # LOAD
        def load_history(filter_type="all", filter_value=None):
            for i in tree.get_children():
                tree.delete(i)

            conn = sqlite3.connect(HISTORY_DB)
            c = conn.cursor()

            query = "SELECT id, username, total, correct, wrong, timestamp, duration FROM history WHERE username = ?"
            params = [self.logged_in_user]

            now = datetime.now()

            if filter_type == "Theo ngày":
                if not filter_value:
                    messagebox.showerror("Lỗi", "Vui lòng nhập ngày.")
                    conn.close()
                    return
                try:
                    date_obj = datetime.strptime(filter_value, "%Y-%m-%d")
                    start = date_obj.strftime("%Y-%m-%d 00:00:00")
                    end = date_obj.strftime("%Y-%m-%d 23:59:59")
                    query += " AND timestamp >= ? AND timestamp <= ?"
                    params.extend([start, end])
                except ValueError:
                    messagebox.showerror("Lỗi", "Định dạng ngày không hợp lệ. Sử dụng YYYY-MM-DD")
                    conn.close()
                    return

            query += " ORDER BY id ASC"
            c.execute(query, params)
            rows = c.fetchall()
            conn.close()

            for r in rows:
                tree.insert("", END, values=r)

        # Khởi tạo load tất cả
        load_history()

        # XÓA DÒNG
        def delete_selected():
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("Cảnh báo", "Bạn phải chọn một dòng để xóa!")
                return

            item = tree.item(sel[0])
            row_id = item["values"][0]

            confirm = messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn xóa ID {row_id}?")
            if not confirm:
                return

            conn = sqlite3.connect(HISTORY_DB)
            c = conn.cursor()

            # Xóa dòng được chọn
            c.execute("DELETE FROM history WHERE id = ?", (row_id,))
            conn.commit()

            # Lấy lại dữ liệu còn lại
            c.execute("SELECT username, total, correct, wrong, timestamp, duration FROM history WHERE username = ? ORDER BY id ASC", (self.logged_in_user,))
            remaining = c.fetchall()

            # Xóa bảng cũ
            c.execute("DROP TABLE IF EXISTS history")

            # Tạo lại bảng mới với ID AUTO_INCREMENT (giữ DEFAULT CURRENT_TIMESTAMP)
            c.execute("""
                CREATE TABLE history(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT,
                    total INTEGER,
                    correct INTEGER,
                    wrong INTEGER,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    duration TEXT,
                    score REAL DEFAULT 0
                )
            """)

            # Chèn lại dữ liệu với thứ tự ID mới
            for row in remaining:
                c.execute(
                    "INSERT INTO history(username, total, correct, wrong, timestamp, duration, score) VALUES (?, ?, ?, ?, ?, ?, 0)",
                    row
                )

            conn.commit()
            conn.close()

            load_history(filter_type_var.get(), date_entry.get() if filter_type_var.get() == "date" else None)

            messagebox.showinfo("Thành công", "Đã xóa và sắp xếp lại ID!")


        def delete_all_history():
            confirm = messagebox.askyesno("Xác nhận", "Bạn có chắc muốn xóa toàn bộ lịch sử làm bài?")
            if not confirm:
                return
            conn = sqlite3.connect(HISTORY_DB)
            c = conn.cursor()
            c.execute("DELETE FROM history WHERE username = ?", (self.logged_in_user,))
            conn.commit()
            conn.close()
            load_history(filter_type_var.get(), date_entry.get() if filter_type_var.get() == "date" else None)
            messagebox.showinfo("Thành công", "Đã xóa toàn bộ lịch sử làm bài!")

        # Button frame
        btn_action_frame = Frame(win, bg="#f8f9fa")
        btn_action_frame.pack(fill=X, padx=15, pady=10)

        Button(btn_action_frame, text="🗑️ Xóa dòng chọn", command=delete_selected, width=20, bg="#e74c3c", fg="white",
               font=("Arial", 10, "bold"), padx=10, pady=8, relief=FLAT, cursor="hand2",
               activebackground="#c0392b", activeforeground="white").pack(side=LEFT, padx=5)
        
        Button(btn_action_frame, text="🗑️ Xóa toàn bộ", command=delete_all_history, width=20, bg="#c0392b", fg="white",
               font=("Arial", 10, "bold"), padx=10, pady=8, relief=FLAT, cursor="hand2",
               activebackground="#a93226", activeforeground="white").pack(side=LEFT, padx=5)

    # ================================
    # TIẾN BỘ HỌC TẬP
    # ================================
    def open_progress_window(self):
        if self.logged_in_user is None:
            messagebox.showerror("Lỗi", "Vui lòng đăng nhập trước!")
            return

        win = Toplevel(self.master)
        win.title("Dữ liệu học tập cá nhân")
        win.geometry("1200x800")

        # Lấy dữ liệu lịch sử
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        c.execute("SELECT total, correct, wrong, timestamp, duration FROM history WHERE username = ? ORDER BY timestamp ASC", (self.logged_in_user,))
        rows = c.fetchall()
        conn.close()

        if not rows:
            messagebox.showinfo("Thông tin", "Bạn chưa làm bài nào để theo dõi tiến bộ.")
            win.destroy()
            return

        # Tính toán thống kê
        total_quizzes = len(rows)
        total_questions = sum(r[0] for r in rows)
        total_correct = sum(r[1] for r in rows)
        total_wrong = sum(r[2] for r in rows)
        avg_score = (total_correct / total_questions) * 100 if total_questions > 0 else 0

        # Thời gian trung bình
        durations = []
        for r in rows:
            if r[4]:
                try:
                    h, m, s = map(int, r[4].split(':'))
                    durations.append(h * 3600 + m * 60 + s)
                except:
                    pass
        avg_duration = sum(durations) / len(durations) if durations else 0
        avg_duration_str = f"{int(avg_duration // 3600):02d}:{int((avg_duration % 3600) // 60):02d}:{int(avg_duration % 60):02d}"

        # Tính streak
        dates = [datetime.strptime(r[3], "%Y-%m-%d %H:%M:%S").date() for r in rows]
        unique_dates = sorted(set(dates))
        current_streak = 0
        max_streak = 0
        streak = 0
        prev_date = None
        for date in unique_dates:
            if prev_date and (date - prev_date).days == 1:
                streak += 1
            else:
                streak = 1
            max_streak = max(max_streak, streak)
            prev_date = date
        # Tính current streak (nếu ngày cuối cùng là hôm nay hoặc hôm qua)
        today = datetime.now().date()
        if unique_dates and (today - unique_dates[-1]).days <= 1:
            current_streak = streak
        else:
            current_streak = 0

        # Phân tích thời gian tốt nhất
        time_scores = {}
        for r in rows:
            if r[4]:
                try:
                    dt = datetime.strptime(r[3], "%Y-%m-%d %H:%M:%S")
                    hour = dt.hour
                    score = (r[1] / r[0]) * 100
                    if hour not in time_scores:
                        time_scores[hour] = []
                    time_scores[hour].append(score)
                except:
                    pass
        best_time = max(time_scores, key=lambda h: sum(time_scores[h])/len(time_scores[h])) if time_scores else None
        best_time_str = f"{best_time}:00-{best_time+1}:00" if best_time else "Chưa có đủ dữ liệu"

        # Tạo notebook cho các tab
        notebook = ttk.Notebook(win)
        notebook.pack(fill=BOTH, expand=True)

        # ===== TAB 1: TỔNG QUAN (Dashboard) =====
        overview_tab = Frame(notebook, bg="#ecf0f1")
        notebook.add(overview_tab, text="📊 Tổng quan")

        # Tiêu đề
        Label(overview_tab, text="THỐNG KÊ HỌC TẬP", font=("Arial", 14, "bold"), bg="#ecf0f1").pack(pady=10)

        # Hàng thẻ 1: Thống kê cơ bản
        cards_frame1 = Frame(overview_tab, bg="#ecf0f1")
        cards_frame1.pack(fill=X, padx=10, pady=10)

        # Thẻ 1: Tổng bài (Xanh)
        card1 = Frame(cards_frame1, bg="#3498db", relief=RIDGE, bd=2, width=200, height=100)
        card1.pack(side=LEFT, padx=10, pady=10)
        Label(card1, text="📚 TỔNG BÀI", font=("Arial", 11, "bold"), bg="#3498db", fg="white").pack(pady=10)
        Label(card1, text=str(total_quizzes), font=("Arial", 24, "bold"), bg="#3498db", fg="white").pack()
        Label(card1, text="bài quiz", font=("Arial", 9), bg="#3498db", fg="white").pack()

        # Thẻ 2: Điểm TB (Vàng)
        card2 = Frame(cards_frame1, bg="#f39c12", relief=RIDGE, bd=2, width=200, height=100)
        card2.pack(side=LEFT, padx=10, pady=10)
        Label(card2, text="⭐ ĐIỂM TB", font=("Arial", 11, "bold"), bg="#f39c12", fg="white").pack(pady=10)
        Label(card2, text=f"{avg_score:.1f}%", font=("Arial", 24, "bold"), bg="#f39c12", fg="white").pack()
        Label(card2, text="trung bình", font=("Arial", 9), bg="#f39c12", fg="white").pack()

        # Thẻ 3: Chuỗi học (Đỏ)
        card3 = Frame(cards_frame1, bg="#e74c3c", relief=RIDGE, bd=2, width=200, height=100)
        card3.pack(side=LEFT, padx=10, pady=10)
        Label(card3, text="🔥 CHUỖI HỌC TẬP HIỆN TẠI", font=("Arial", 11, "bold"), bg="#e74c3c", fg="white").pack(pady=10)
        Label(card3, text=f"{current_streak}", font=("Arial", 24, "bold"), bg="#e74c3c", fg="white").pack()
        Label(card3, text="ngày", font=("Arial", 9), bg="#e74c3c", fg="white").pack()

        # Thẻ 4: Chuỗi dài nhất (Tím)
        card4 = Frame(cards_frame1, bg="#9b59b6", relief=RIDGE, bd=2, width=200, height=100)
        card4.pack(side=LEFT, padx=10, pady=10)
        Label(card4, text="🏅 CHUỖI HỌC TẬP TỐT NHẤT", font=("Arial", 11, "bold"), bg="#9b59b6", fg="white").pack(pady=10)
        Label(card4, text=f"{max_streak}", font=("Arial", 24, "bold"), bg="#9b59b6", fg="white").pack()
        Label(card4, text="ngày", font=("Arial", 9), bg="#9b59b6", fg="white").pack()

        # Hàng thẻ 2: Thông tin thêm
        cards_frame2 = Frame(overview_tab, bg="#ecf0f1")
        cards_frame2.pack(fill=X, padx=10, pady=10)

        # Thẻ 5: Tổng câu đúng
        card5 = Frame(cards_frame2, bg="#27ae60", relief=RIDGE, bd=2, width=200, height=100)
        card5.pack(side=LEFT, padx=10, pady=10)
        Label(card5, text="✅ ĐỘ CHÍNH XÁC", font=("Arial", 11, "bold"), bg="#27ae60", fg="white").pack(pady=10)
        Label(card5, text=str(total_correct), font=("Arial", 24, "bold"), bg="#27ae60", fg="white").pack()
        Label(card5, text=f"/{total_questions}", font=("Arial", 9, "bold"), bg="#27ae60", fg="white").pack()

        # Thẻ 6: Thời gian tốt nhất
        card6 = Frame(cards_frame2, bg="#1abc9c", relief=RIDGE, bd=2, width=200, height=100)
        card6.pack(side=LEFT, padx=10, pady=10)
        Label(card6, text="⏰ THỜI GIAN LÀM BÀI CÓ HIỆU SUẤT TỐT NHẤT", font=("Arial", 11, "bold"), bg="#1abc9c", fg="white").pack(pady=10)
        Label(card6, text=best_time_str, font=("Arial", 14, "bold"), bg="#1abc9c", fg="white").pack()
        Label(card6, text="làm tốt nhất", font=("Arial", 9), bg="#1abc9c", fg="white").pack()

        # Thẻ 7: Thời gian trung bình
        card7 = Frame(cards_frame2, bg="#34495e", relief=RIDGE, bd=2, width=200, height=100)
        card7.pack(side=LEFT, padx=10, pady=10)
        Label(card7, text="⏱️ THỜI GIAN TB", font=("Arial", 11, "bold"), bg="#34495e", fg="white").pack(pady=10)
        Label(card7, text=avg_duration_str, font=("Arial", 14, "bold"), bg="#34495e", fg="white").pack()
        Label(card7, text="trung bình", font=("Arial", 9), bg="#34495e", fg="white").pack()

        # ===== TAB 2: PHÂN TÍCH KỸ NĂNG =====
        analysis_tab = Frame(notebook)
        notebook.add(analysis_tab, text="📈 Phân tích kỹ năng")

        # Biểu đồ đường cải thiện
        fig1, ax1 = plt.subplots(figsize=(10, 5))
        timestamps = [datetime.strptime(r[3], "%Y-%m-%d %H:%M:%S") for r in rows]
        scores = [(r[1] / r[0]) * 100 for r in rows]

        # Nhóm theo ngày
        date_scores = {}
        for ts, score in zip(timestamps, scores):
            date = ts.date()
            if date not in date_scores:
                date_scores[date] = []
            date_scores[date].append(score)

        dates = sorted(date_scores.keys())
        avg_scores = [sum(date_scores[d]) / len(date_scores[d]) for d in dates]

        ax1.plot(dates, avg_scores, marker='o', linestyle='-', linewidth=2, markersize=6, color="#3498db")
        
        # Đường xu hướng
        if len(dates) > 1:
            x = [i for i in range(len(dates))]
            z = np.polyfit(x, avg_scores, 1)
            p = np.poly1d(z)
            ax1.plot(dates, p(x), "r--", linewidth=1, label="Xu hướng", color="#e74c3c")

        ax1.set_title("Điểm số trung bình theo ngày", fontsize=12, fontweight='bold')
        ax1.set_xlabel("Ngày")
        ax1.set_ylabel("Độ chính xác (%)")
        ax1.grid(True, alpha=0.3)
        ax1.legend()
        plt.setp(ax1.xaxis.get_majorticklabels(), rotation=45)

        canvas1 = FigureCanvasTkAgg(fig1, master=analysis_tab)
        canvas1.draw()
        canvas1.get_tk_widget().pack(fill=BOTH, expand=True)

        # ===== TAB 3: LỊCH SỬ & KHEN THƯỞNG =====
        history_tab = Frame(notebook, bg="#ecf0f1")
        notebook.add(history_tab, text="🏆 Lịch sử & Khen thưởng")

        # Phần thống kê chi tiết
        Label(history_tab, text="📋 THỐNG KÊ CHI TIẾT", font=("Arial", 12, "bold"), bg="#ecf0f1").pack(pady=10)

        stats_frame = Frame(history_tab, bg="white", relief=RIDGE, bd=1)
        stats_frame.pack(fill=BOTH, expand=True, padx=10, pady=10)

        stats_text = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  📊 TỔNG QUÁT:
    • Tổng số bài làm: {total_quizzes} bài
    • Tổng câu hỏi: {total_questions} câu
    • Tổng câu đúng: {total_correct} câu ✅
    • Tổng câu sai: {total_wrong} câu ❌

  📈 HIỆU SUẤT:
    • Điểm trung bình: {avg_score:.2f}%
    • Thời gian làm bài TB: {avg_duration_str}
    • Chuỗi học tập hiện tại: {current_streak} ngày 🔥
    • Chuỗi học tập dài nhất: {max_streak} ngày 🏅

  ⏰ THỜI GIAN TỐT NHẤT:
    • Khoảng thời gian: {best_time_str}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  💡 GỢI Ý CẢI THIỆN:
    • Hãy cố gắng duy trì chuỗi học tập hàng ngày!
    • Luyện tập vào {best_time_str} để đạt điểm cao nhất.
    • Tăng số lượng bài làm hàng ngày để cải thiện kỹ năng.
    • Tập trung vào các câu hỏi thường sai để cải thiện.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
        """

        text_widget = ScrolledText(stats_frame, wrap=WORD, font=("Courier", 10), bg="white", fg="#2c3e50")
        text_widget.insert(END, stats_text)
        text_widget.config(state=DISABLED)
        text_widget.pack(fill=BOTH, expand=True, padx=10, pady=10)

    # ================================
    # XÓA TÀI KHOẢN
    # ================================
    def delete_account(self):
        confirm = messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn xóa tài khoản {self.logged_in_user}? Tất cả dữ liệu sẽ bị mất!")
        if not confirm:
            return

        # Xóa user
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        c.execute("DELETE FROM users WHERE student_id = ?", (self.logged_in_user,))
        # Xóa lịch sử của user
        c.execute("DELETE FROM history WHERE username = ?", (self.logged_in_user,))
        conn.commit()
        conn.close()

        messagebox.showinfo("Thành công", "Tài khoản đã được xóa. Ứng dụng sẽ thoát.")
        self.master.destroy()

    def open_levels_window(self):
        if self.logged_in_user is None:
            messagebox.showerror("Lỗi", "Vui lòng đăng nhập trước!")
            return

        win = Toplevel(self.master)
        win.title("Hệ thống bậc xếp hạng")
        win.geometry("900x700")
        win.resizable(True, True)

        # Header
        header_frame = Frame(win, bg="#9b59b6", height=80)
        header_frame.pack(fill=X)
        header_frame.pack_propagate(False)
        
        Label(header_frame, text="🏆 HỆ THỐNG BẬC XẾP HẠNG", font=("Arial", 18, "bold"), bg="#9b59b6", fg="white").pack(pady=(12, 3))
        Label(header_frame, text="Tích lũy kinh nghiệm để nâng cao bậc xếp hạng của bạn", font=("Arial", 11), bg="#9b59b6", fg="#ecf0f1").pack(pady=(0, 8))

        # Lấy XP hiện tại
        conn = sqlite3.connect(HISTORY_DB)
        c = conn.cursor()
        c.execute("SELECT xp FROM user_stats WHERE username = ?", (self.logged_in_user,))
        xp_row = c.fetchone()
        current_xp = xp_row[0] if xp_row else 0
        conn.close()

        # Content frame
        content_frame = Frame(win, bg="#f8f9fa")
        content_frame.pack(fill=BOTH, expand=True, padx=15, pady=15)

        # Current XP display
        xp_info_frame = Frame(content_frame, bg="white", relief=RIDGE, bd=1)
        xp_info_frame.pack(fill=X, pady=(0, 15))
        
        current_level, current_badge, current_threshold = get_badge_info(current_xp)
        next_level_info = None
        for level, thresh in BADGE_LEVELS:
            if thresh > current_xp:
                next_level_info = (level, thresh)
                break
        
        xp_display = Frame(xp_info_frame, bg="white")
        xp_display.pack(fill=X, padx=15, pady=15)
        
        Label(xp_display, text="📊 THÔNG TIN HIỆN TẠI", font=("Arial", 11, "bold"), bg="white", fg="#2c3e50").pack(anchor=W, pady=(0, 10))
        
        info_row = Frame(xp_display, bg="white")
        info_row.pack(fill=X, pady=5)
        
        Label(info_row, text=f"⭐ Level: {current_level}", font=("Arial", 12, "bold"), bg="white", fg="#e67e22").pack(side=LEFT, padx=20)
        Label(info_row, text=f"🎖️ {current_badge}", font=("Arial", 12, "bold"), bg="white", fg="#9b59b6").pack(side=LEFT, padx=20)
        Label(info_row, text=f"✨ XP: {current_xp:,}", font=("Arial", 12, "bold"), bg="white", fg="#16a085").pack(side=LEFT, padx=20)
        
        if next_level_info:
            remaining_xp = next_level_info[1] - current_xp
            Label(xp_display, text=f"🎯 Cần thêm {remaining_xp:,} XP để lên Level {next_level_info[0]}", font=("Arial", 10), bg="white", fg="#7f8c8d").pack(anchor=W, pady=(10, 0))

        # Ranking table frame
        table_label = Label(content_frame, text="📋 BẢNG XẾP HẠNG", font=("Arial", 11, "bold"), bg="#f8f9fa", fg="#2c3e50")
        table_label.pack(anchor=W, pady=(15, 10))

        frame = Frame(content_frame, bg="white", relief=RIDGE, bd=1)
        frame.pack(fill=BOTH, expand=True)

        # Treeview
        tree = ttk.Treeview(frame, columns=("Level", "Badge", "XP Required", "Status"), show="headings", height=25)
        tree.heading("Level", text="⭐ Level")
        tree.heading("Badge", text="🎖️ Danh hiệu")
        tree.heading("XP Required", text="✨ XP Yêu cầu")
        tree.heading("Status", text="✓ Trạng thái")

        tree.column("Level", width=80, anchor=CENTER)
        tree.column("Badge", width=150, anchor=CENTER)
        tree.column("XP Required", width=150, anchor=CENTER)
        tree.column("Status", width=120, anchor=CENTER)

        scrollbar = ttk.Scrollbar(frame, orient=VERTICAL, command=tree.yview)
        tree.configure(yscroll=scrollbar.set)

        tree.pack(side=LEFT, fill=BOTH, expand=True)
        scrollbar.pack(side=RIGHT, fill=Y)

        # Thêm dữ liệu
        for level, xp_thresh in BADGE_LEVELS:
            badge = get_badge_info(xp_thresh)[1]  # Lấy badge name
            if current_xp >= xp_thresh:
                status = "✅ Đã đạt"
                tag = "unlocked"
            else:
                status = "🔒 Chưa đạt"
                tag = "locked"
            tree.insert("", END, values=(level, badge, f"{xp_thresh:,}", status), tags=(tag,))
        
        # Configure tags for coloring
        tree.tag_configure("unlocked", foreground="#27ae60")
        tree.tag_configure("locked", foreground="#95a5a6")

        # Label hiển thị XP hiện tại
        footer_frame = Frame(win, bg="#f8f9fa", height=50)
        footer_frame.pack(fill=X, padx=15, pady=10)
        footer_frame.pack_propagate(False)
        
        Label(footer_frame, text=f"XP hiện tại: {current_xp:,} | Bậc hiện tại: Level {current_level} ({current_badge})", 
              font=("Arial", 11, "bold"), bg="#f8f9fa", fg="#2c3e50").pack(side=LEFT, padx=10)

    # ================================
    # ĐĂNG XUẤT TÀI KHOẢN
    # ================================
    def logout_account(self):
        confirm = messagebox.askyesno("Xác nhận", "Bạn có chắc muốn đăng xuất?")
        if not confirm:
            return

        # Reset trạng thái
        self.logged_in_user = None
        self.user_role = None

        # Ẩn giao diện chính
        self.master.withdraw()

        # Tạo lại cửa sổ đăng nhập
        self.create_login_window()

        # Chờ đăng nhập lại
        self.master.wait_window(self.login_win)

        if self.logged_in_user is None:
            self.master.destroy()
            return

        # Nếu đăng nhập thành công, hiển thị lại giao diện chính
        self.master.deiconify()
        # Xóa các widget cũ và tạo lại
        for widget in self.master.winfo_children():
            widget.destroy()
        self.create_main_interface()


# ================================
# RUN APP
# ================================
if __name__ == "__main__":
    root = Tk()
    app = QuizApp(root)
    root.mainloop()
