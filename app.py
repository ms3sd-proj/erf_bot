import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
import sqlite3
from datetime import datetime, timedelta
import schedule
import time
import threading
import uuid
import logging
logging.basicConfig(
    filename='bot.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)


TOKEN = ""  
CHANNEL_ID = "@" 
ADMIN_IDS = [100163047]  


bot = telebot.TeleBot(TOKEN)

def get_db_connection():
    conn = sqlite3.connect('bot_data.db', check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                first_name TEXT,
                birth_date TEXT
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS servers (
                user_id INTEGER,
                server_name TEXT,
                purchase_date TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS services (
                service_id TEXT PRIMARY KEY,
                service_name TEXT,
                service_description TEXT,
                service_link TEXT
            )
        ''')
        default_settings = {
            'birthday_message': '🎉 تولدت مبارک {name}! آرزوی بهترین‌ها برایت داریم!',
            'server_reminder_message': 'یادآوری: سرور {server_name} شما در تاریخ {date} سررسید می‌شود.',
            'services_text': 'ما خدمات متنوعی ارائه می‌دهیم!',
            'portfolio_text': 'نمونه کارهای ما را مشاهده کنید.',
            'portfolio_link': 'https://yourwebsite.com/portfolio',
            'portfolio_button_text': 'مشاهده نمونه کارها',
            'website_text': 'به وبسایت ما سر بزنید!',
            'website_link': 'https://yourwebsite.com',
            'website_button_text': 'ورود به وبسایت',
            'contact_text': 'با ما در ارتباط باشید:',
            'contact_link': 'https://t.me/your_contact_id',
            'contact_button_text': 'تماس با ما'
        }
        for key, value in default_settings.items():
            cursor.execute('INSERT OR IGNORE INTO settings (setting_key, setting_value) VALUES (?, ?)', (key, value))
        conn.commit()
        conn.close()
    except sqlite3.Error as e:
        logging.error(f"Database initialization error: {e}")

init_db()


def check_subscription(user_id):
    try:
        member = bot.get_chat_member(CHANNEL_ID, user_id)
        return member.status in ['member', 'administrator', 'creator']
    except Exception as e:
        logging.error(f"Subscription check error for user {user_id}: {e}")
        return False

def main_menu(is_admin=False):
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("خدمات ارینتک"))
    markup.add(KeyboardButton("نمونه کارهای ما"))
    markup.add(KeyboardButton("وبسایت ما"))
    markup.add(KeyboardButton("یادآوری تاریخ سرور"))
    markup.add(KeyboardButton("ارتباط با ما"))
    if is_admin:
        markup.add(KeyboardButton("پنل ادمین"))
    return markup


def admin_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(KeyboardButton("مشاهده کاربران"))
    markup.add(KeyboardButton("تغییر کانال"))
    markup.add(KeyboardButton("تغییر متن تبریک تولد"))
    markup.add(KeyboardButton("تغییر متن یادآوری سرور"))
    markup.add(KeyboardButton("مدیریت خدمات"))
    markup.add(KeyboardButton("تغییر متن‌های دیگر"))
    markup.add(KeyboardButton("ارسال اطلاع‌رسانی"))
    markup.add(KeyboardButton("بازگشت به منوی اصلی"))
    return markup


def back_markup(menu_type):
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    if menu_type == 'main':
        markup.add(KeyboardButton("بازگشت به منوی اصلی"))
    elif menu_type == 'admin':
        markup.add(KeyboardButton("بازگشت به منوی ادمین"))
    elif menu_type == 'service_management':
        markup.add(KeyboardButton("بازگشت به مدیریت خدمات"))
    return markup


@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    logging.info(f"Start command received from user {user_id}")
    if not check_subscription(user_id):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("عضویت در کانال", url=f"https://t.me/{CHANNEL_ID[1:]}"))
        markup.add(InlineKeyboardButton("عضو شدم ✅", callback_data="check_subscription"))
        bot.send_message(message.chat.id, "لطفاً ابتدا در کانال ما عضو شوید:", reply_markup=markup)
        return
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        if cursor.fetchone() is None:
            bot.send_message(message.chat.id, "لطفاً نام خود را وارد کنید:", reply_markup=back_markup('main'))
            bot.register_next_step_handler(message, get_name)
        else:
            bot.send_message(message.chat.id, "خوش آمدید!", reply_markup=main_menu(user_id in ADMIN_IDS))
        conn.close()
    except sqlite3.Error as e:
        logging.error(f"Database error in start: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")

def get_name(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی اصلی":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=main_menu(user_id in ADMIN_IDS))
        return
    try:
        name = message.text
        bot.send_message(message.chat.id, "لطفاً تاریخ تولد خود را به فرمت YYYY-MM-DD وارد کنید:", reply_markup=back_markup('main'))
        bot.register_next_step_handler(message, lambda m: get_birth_date(m, name))
    except Exception as e:
        logging.error(f"Error in get_name for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")

def get_birth_date(message, name):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی اصلی":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=main_menu(user_id in ADMIN_IDS))
        return
    try:
        birth_date = message.text
        datetime.strptime(birth_date, '%Y-%m-%d')
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('INSERT INTO users (user_id, first_name, birth_date) VALUES (?, ?, ?)',
                      (user_id, name, birth_date))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "اطلاعات شما ثبت شد!", reply_markup=main_menu(user_id in ADMIN_IDS))
    except ValueError:
        bot.send_message(message.chat.id, "فرمت تاریخ اشتباه است. لطفاً به صورت YYYY-MM-DD وارد کنید:", reply_markup=back_markup('main'))
        bot.register_next_step_handler(message, lambda m: get_birth_date(m, name))
    except sqlite3.Error as e:
        logging.error(f"Database error in get_birth_date for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")


@bot.callback_query_handler(func=lambda call: call.data == "check_subscription")
def callback_check_subscription(call):
    try:
        if check_subscription(call.from_user.id):
            bot.delete_message(call.message.chat.id, call.message.message_id)
            start(call.message)
        else:
            bot.answer_callback_query(call.id, "لطفاً ابتدا در کانال عضو شوید!")
    except Exception as e:
        logging.error(f"Error in callback_check_subscription: {e}")
        bot.answer_callback_query(call.id, "خطایی رخ داد!")


@bot.callback_query_handler(func=lambda call: call.data.startswith("service_"))
def callback_service(call):
    try:
        service_id = call.data.split("_")[1]
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT service_description, service_link FROM services WHERE service_id = ?', (service_id,))
        result = cursor.fetchone()
        conn.close()
        if result:
            description, link = result
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton("ورود به صفحه", url=link))
            bot.send_message(call.message.chat.id, description, reply_markup=markup)
        else:
            bot.send_message(call.message.chat.id, "خدمت یافت نشد.")
    except Exception as e:
        logging.error(f"Error in callback_service: {e}")
        bot.send_message(call.message.chat.id, "خطایی رخ داد.")


@bot.message_handler(func=lambda message: message.text in [
    "خدمات ارینتک", "نمونه کارهای ما", "وبسایت ما", "یادآوری تاریخ سرور", "ارتباط با ما", "پنل ادمین",
    "بازگشت به منوی اصلی"
])
def handle_menu(message):
    user_id = message.from_user.id
    if not check_subscription(user_id):
        start(message)
        return

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        if message.text == "خدمات ارینتک":
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('services_text',))
            text = cursor.fetchone()[0]
            markup = InlineKeyboardMarkup()
            cursor.execute('SELECT service_id, service_name FROM services')
            for service_id, service_name in cursor.fetchall():
                markup.add(InlineKeyboardButton(service_name, callback_data=f"service_{service_id}"))
            bot.send_message(message.chat.id, text, reply_markup=markup)
        
        elif message.text == "نمونه کارهای ما":
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('portfolio_text',))
            text = cursor.fetchone()[0]
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('portfolio_link',))
            link = cursor.fetchone()[0]
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('portfolio_button_text',))
            button_text = cursor.fetchone()[0]
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(button_text, url=link))
            bot.send_message(message.chat.id, text, reply_markup=markup)
        
        elif message.text == "وبسایت ما":
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('website_text',))
            text = cursor.fetchone()[0]
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('website_link',))
            link = cursor.fetchone()[0]
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('website_button_text',))
            button_text = cursor.fetchone()[0]
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(button_text, url=link))
            bot.send_message(message.chat.id, text, reply_markup=markup)
        
        elif message.text == "یادآوری تاریخ سرور":
            bot.send_message(message.chat.id, "لطفاً نام سرور یا سایت را وارد کنید:", reply_markup=back_markup('main'))
            bot.register_next_step_handler(message, get_server_name)
        
        elif message.text == "ارتباط با ما":
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('contact_text',))
            text = cursor.fetchone()[0]
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('contact_link',))
            link = cursor.fetchone()[0]
            cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('contact_button_text',))
            button_text = cursor.fetchone()[0]
            markup = InlineKeyboardMarkup()
            markup.add(InlineKeyboardButton(button_text, url=link))
            bot.send_message(message.chat.id, text, reply_markup=markup)
        
        elif message.text == "پنل ادمین" and user_id in ADMIN_IDS:
            bot.send_message(message.chat.id, "پنل ادمین:", reply_markup=admin_menu())
        
        elif message.text == "بازگشت به منوی اصلی":
            bot.send_message(message.chat.id, "منوی اصلی:", reply_markup=main_menu(user_id in ADMIN_IDS))
        conn.close()
    except sqlite3.Error as e:
        logging.error(f"Database error in handle_menu: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")


def get_server_name(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی اصلی":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=main_menu(user_id in ADMIN_IDS))
        return
    try:
        server_name = message.text
        bot.send_message(message.chat.id, "لطفاً تاریخ خرید سرور را به فرمت YYYY-MM-DD وارد کنید:", reply_markup=back_markup('main'))
        bot.register_next_step_handler(message, lambda m: get_server_date(m, server_name))
    except Exception as e:
        logging.error(f"Error in get_server_name for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")

def get_server_date(message, server_name):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی اصلی":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=main_menu(user_id in ADMIN_IDS))
        return
    try:
        purchase_date = message.text
        datetime.strptime(purchase_date, '%Y-%m-%d')
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('INSERT INTO servers (user_id, server_name, purchase_date) VALUES (?, ?, ?)',
                      (user_id, server_name, purchase_date))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "سرور ثبت شد!", reply_markup=main_menu(user_id in ADMIN_IDS))
    except ValueError:
        bot.send_message(message.chat.id, "فرمت تاریخ اشتباه است. لطفاً به صورت YYYY-MM-DD وارد کنید:", reply_markup=back_markup('main'))
        bot.register_next_step_handler(message, lambda m: get_server_date(m, server_name))
    except sqlite3.Error as e:
        logging.error(f"Database error in get_server_date: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")

@bot.message_handler(func=lambda message: message.text in [
    "مشاهده کاربران", "تغییر کانال", "تغییر متن تبریک تولد", "تغییر متن یادآوری سرور",
    "مدیریت خدمات", "تغییر متن‌های دیگر", "ارسال اطلاع‌رسانی"
])
def handle_admin_menu(message):
    user_id = message.from_user.id
    if user_id not in ADMIN_IDS:
        return

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        if message.text == "مشاهده کاربران":
            cursor.execute('SELECT user_id, first_name, birth_date FROM users')
            users = cursor.fetchall()
            if not users:
                bot.send_message(message.chat.id, "کاربری یافت نشد.", reply_markup=admin_menu())
            else:
                response = "لیست کاربران:\n"
                for user in users:
                    response += f"ID: {user[0]}, نام: {user[1]}, تاریخ تولد: {user[2]}\n"
                bot.send_message(message.chat.id, response, reply_markup=admin_menu())
        
        elif message.text == "تغییر کانال":
            bot.send_message(message.chat.id, "لطفاً آیدی کانال جدید را وارد کنید (مثال: @ChannelID):", reply_markup=back_markup('admin'))
            bot.register_next_step_handler(message, change_channel)
        
        elif message.text == "تغییر متن تبریک تولد":
            bot.send_message(message.chat.id, "لطفاً متن جدید تبریک تولد را وارد کنید:", reply_markup=back_markup('admin'))
            bot.register_next_step_handler(message, change_birthday_message)
        
        elif message.text == "تغییر متن یادآوری سرور":
            bot.send_message(message.chat.id, "لطفاً متن جدید یادآوری سرور را وارد کنید:", reply_markup=back_markup('admin'))
            bot.register_next_step_handler(message, change_server_reminder_message)
        
        elif message.text == "مدیریت خدمات":
            markup = ReplyKeyboardMarkup(resize_keyboard=True)
            markup.add(KeyboardButton("افزودن خدمت"), KeyboardButton("حذف خدمت"), KeyboardButton("ویرایش خدمت"))
            markup.add(KeyboardButton("بازگشت به منوی ادمین"))
            bot.send_message(message.chat.id, "مدیریت خدمات:", reply_markup=markup)
        
        elif message.text == "تغییر متن‌های دیگر":
            markup = ReplyKeyboardMarkup(resize_keyboard=True)
            markup.add(KeyboardButton("تغییر متن خدمات"))
            markup.add(KeyboardButton("تغییر متن و لینک نمونه کارها"))
            markup.add(KeyboardButton("تغییر متن و لینک وبسایت"))
            markup.add(KeyboardButton("تغییر متن و لینک ارتباط با ما"))
            markup.add(KeyboardButton("بازگشت به منوی ادمین"))
            bot.send_message(message.chat.id, "انتخاب کنید:", reply_markup=markup)
        
        elif message.text == "ارسال اطلاع‌رسانی":
            bot.send_message(message.chat.id, "لطفاً متن اطلاع‌رسانی را وارد کنید:", reply_markup=back_markup('admin'))
            bot.register_next_step_handler(message, send_broadcast)
        conn.close()
    except sqlite3.Error as e:
        logging.error(f"Database error in handle_admin_menu: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")

@bot.message_handler(func=lambda message: message.text in ["افزودن خدمت", "حذف خدمت", "ویرایش خدمت", "بازگشت به منوی ادمین"])
def handle_service_management(message):
    user_id = message.from_user.id
    if message.text == "افزودن خدمت":
        bot.send_message(message.chat.id, "لطفاً نام خدمت را وارد کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, get_service_name)
    elif message.text == "حذف خدمت":
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT service_name FROM services')
            services = cursor.fetchall()
            conn.close()
            if not services:
                bot.send_message(message.chat.id, "خدمتی یافت نشد.", reply_markup=admin_menu())
            else:
                markup = ReplyKeyboardMarkup(resize_keyboard=True)
                for service in services:
                    markup.add(KeyboardButton(service[0]))
                markup.add(KeyboardButton("بازگشت به منوی ادمین"))
                bot.send_message(message.chat.id, "خدمت را برای حذف انتخاب کنید:", reply_markup=markup)
                bot.register_next_step_handler(message, delete_service)
        except sqlite3.Error as e:
            logging.error(f"Database error in handle_service_management: {e}")
            bot.send_message(message.chat.id, "خطایی رخ داد.")
    elif message.text == "ویرایش خدمت":
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT service_name FROM services')
            services = cursor.fetchall()
            conn.close()
            if not services:
                bot.send_message(message.chat.id, "خدمتی یافت نشد.", reply_markup=admin_menu())
            else:
                markup = ReplyKeyboardMarkup(resize_keyboard=True)
                for service in services:
                    markup.add(KeyboardButton(service[0]))
                markup.add(KeyboardButton("بازگشت به منوی ادمین"))
                bot.send_message(message.chat.id, "خدمت را برای ویرایش انتخاب کنید:", reply_markup=markup)
                bot.register_next_step_handler(message, edit_service_select)
        except sqlite3.Error as e:
            logging.error(f"Database error in handle_service_management: {e}")
            bot.send_message(message.chat.id, "خطایی رخ داد.")
    elif message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "پنل ادمین:", reply_markup=admin_menu())

def get_service_name(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        service_name = message.text
        bot.send_message(message.chat.id, "لطفاً توضیحات خدمت را وارد کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, lambda m: get_service_description(m, service_name))
    except Exception as e:
        logging.error(f"Error in get_service_name for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")

def get_service_description(message, service_name):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        description = message.text
        bot.send_message(message.chat.id, "لطفاً لینک خدمت را وارد کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, lambda m: get_service_link(m, service_name, description))
    except Exception as e:
        logging.error(f"Error in get_service_description for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد. لطفاً دوباره امتحان کنید.")

def get_service_link(message, service_name, description):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        link = message.text
        conn = get_db_connection()
        cursor = conn.cursor()
        service_id = str(uuid.uuid4())
        cursor.execute('INSERT INTO services (service_id, service_name, service_description, service_link) VALUES (?, ?, ?, ?)',
                      (service_id, service_name, description, link))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "خدمت اضافه شد!", reply_markup=admin_menu())
    except sqlite3.Error as e:
        logging.error(f"Database error in get_service_link: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def delete_service(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        service_name = message.text
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM services WHERE service_name = ?', (service_name,))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "خدمت حذف شد!", reply_markup=admin_menu())
    except sqlite3.Error as e:
        logging.error(f"Database error in delete_service: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def edit_service_select(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        service_name = message.text
        bot.send_message(message.chat.id, "لطفاً نام جدید خدمت را وارد کنید (یا همان قبلی):", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, lambda m: edit_service_name(m, service_name))
    except Exception as e:
        logging.error(f"Error in edit_service_select for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def edit_service_name(message, old_name):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        new_name = message.text
        bot.send_message(message.chat.id, "لطفاً توضیحات جدید خدمت را وارد کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, lambda m: edit_service_description(m, old_name, new_name))
    except Exception as e:
        logging.error(f"Error in edit_service_name for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def edit_service_description(message, old_name, new_name):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        description = message.text
        bot.send_message(message.chat.id, "لطفاً لینک جدید خدمت را وارد کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, lambda m: edit_service_link(m, old_name, new_name, description))
    except Exception as e:
        logging.error(f"Error in edit_service_description for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def edit_service_link(message, old_name, new_name, description):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        link = message.text
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE services SET service_name = ?, service_description = ?, service_link = ? WHERE service_name = ?',
                      (new_name, description, link, old_name))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "خدمت ویرایش شد!", reply_markup=admin_menu())
    except sqlite3.Error as e:
        logging.error(f"Database error in edit_service_link: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

@bot.message_handler(func=lambda message: message.text in [
    "تغییر متن خدمات", "تغییر متن و لینک نمونه کارها", "تغییر متن و لینک وبسایت", "تغییر متن و لینک ارتباط با ما",
    "بازگشت به منوی ادمین"
])
def handle_text_changes(message):
    user_id = message.from_user.id
    if message.text == "تغییر متن خدمات":
        bot.send_message(message.chat.id, "لطفاً متن جدید خدمات را وارد کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, change_services_text)
    elif message.text == "تغییر متن و لینک نمونه کارها":
        bot.send_message(message.chat.id, "لطفاً متن و لینک جدید نمونه کارها را وارد کنید (فرمت: متن | لینک):", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, change_portfolio)
    elif message.text == "تغییر متن و لینک وبسایت":
        bot.send_message(message.chat.id, "لطفاً متن و لینک جدید وبسایت را وارد کنید (فرمت: متن | لینک):", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, change_website)
    elif message.text == "تغییر متن و لینک ارتباط با ما":
        bot.send_message(message.chat.id, "لطفاً متن و لینک جدید ارتباط با ما را وارد کنید (فرمت: متن | لینک):", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, change_contact)
    elif message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "پنل ادمین:", reply_markup=admin_menu())

def change_channel(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        global CHANNEL_ID
        CHANNEL_ID = message.text
        bot.send_message(message.chat.id, "کانال تغییر کرد!", reply_markup=admin_menu())
    except Exception as e:
        logging.error(f"Error in change_channel for user {user_id}: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def change_birthday_message(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (message.text, 'birthday_message'))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "متن تبریک تولد تغییر کرد!", reply_markup=admin_menu())
    except sqlite3.Error as e:
        logging.error(f"Database error in change_birthday_message: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def change_server_reminder_message(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (message.text, 'server_reminder_message'))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "متن یادآوری سرور تغییر کرد!", reply_markup=admin_menu())
    except sqlite3.Error as e:
        logging.error(f"Database error in change_server_reminder_message: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def change_services_text(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (message.text, 'services_text'))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "متن خدمات تغییر کرد!", reply_markup=admin_menu())
    except sqlite3.Error as e:
        logging.error(f"Database error in change_services_text: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def change_portfolio(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        text, link = message.text.split('|', 1)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (text.strip(), 'portfolio_text'))
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (link.strip(), 'portfolio_link'))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "متن و لینک نمونه کارها تغییر کرد!", reply_markup=admin_menu())
    except ValueError:
        bot.send_message(message.chat.id, "فرمت اشتباه است. لطفاً دوباره امتحان کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, change_portfolio)
    except sqlite3.Error as e:
        logging.error(f"Database error in change_portfolio: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def change_website(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        text, link = message.text.split('|', 1)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (text.strip(), 'website_text'))
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (link.strip(), 'website_link'))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "متن و لینک وبسایت تغییر کرد!", reply_markup=admin_menu())
    except ValueError:
        bot.send_message(message.chat.id, "فرمت اشتباه است. لطفاً دوباره امتحان کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, change_website)
    except sqlite3.Error as e:
        logging.error(f"Database error in change_website: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def change_contact(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        text, link = message.text.split('|', 1)
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (text.strip(), 'contact_text'))
        cursor.execute('UPDATE settings SET setting_value = ? WHERE setting_key = ?', (link.strip(), 'contact_link'))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, "متن و لینک ارتباط با ما تغییر کرد!", reply_markup=admin_menu())
    except ValueError:
        bot.send_message(message.chat.id, "فرمت اشتباه است. لطفاً دوباره امتحان کنید:", reply_markup=back_markup('admin'))
        bot.register_next_step_handler(message, change_contact)
    except sqlite3.Error as e:
        logging.error(f"Database error in change_contact: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def send_broadcast(message):
    user_id = message.from_user.id
    if message.text == "بازگشت به منوی ادمین":
        bot.send_message(message.chat.id, "عملیات لغو شد.", reply_markup=admin_menu())
        return
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT user_id FROM users')
        users = cursor.fetchall()
        conn.close()
        for user in users:
            try:
                bot.send_message(user[0], message.text)
                time.sleep(0.1) 
            except Exception as e:
                logging.error(f"Error sending broadcast to user {user[0]}: {e}")
                continue
        bot.send_message(message.chat.id, "اطلاع‌رسانی ارسال شد!", reply_markup=admin_menu())
    except sqlite3.Error as e:
        logging.error(f"Database error in send_broadcast: {e}")
        bot.send_message(message.chat.id, "خطایی رخ داد.")

def check_birthdays_and_servers():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        today = datetime.now().strftime('%m-%d')
        cursor.execute('SELECT user_id, first_name, birth_date FROM users')
        users = cursor.fetchall()
        cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('birthday_message',))
        birthday_message = cursor.fetchone()[0]
        
        for user in users:
            user_id, name, birth_date = user
            if birth_date[5:] == today:
                try:
                    bot.send_message(user_id, birthday_message.format(name=name))
                except Exception as e:
                    logging.error(f"Error sending birthday message to user {user_id}: {e}")
        
        cursor.execute('SELECT user_id, server_name, purchase_date FROM servers')
        servers = cursor.fetchall()
        cursor.execute('SELECT setting_value FROM settings WHERE setting_key = ?', ('server_reminder_message',))
        server_message = cursor.fetchone()[0]
        
        for server in servers:
            user_id, server_name, purchase_date = server
            try:
                purchase = datetime.strptime(purchase_date, '%Y-%m-%d')
                expiry = purchase + timedelta(days=30)
                three_days_before = expiry - timedelta(days=3)
                today_date = datetime.now().date()
                
                if today_date in [three_days_before.date(), expiry.date()]:
                    bot.send_message(user_id, server_message.format(server_name=server_name, date=expiry.strftime('%Y-%m-%d')))
            except Exception as e:
                logging.error(f"Error processing server reminder for user {user_id}, server {server_name}: {e}")
        conn.close()
    except sqlite3.Error as e:
        logging.error(f"Database error in check_birthdays_and_servers: {e}")

def run_scheduler():
    schedule.every().day.at("00:00").do(check_birthdays_and_servers)
    while True:
        try:
            schedule.run_pending()
            time.sleep(60)
        except Exception as e:
            logging.error(f"Scheduler error: {e}")
            time.sleep(60)


scheduler_thread = threading.Thread(target=run_scheduler)
scheduler_thread.daemon = True
scheduler_thread.start()

def run_bot():
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=5)
        except Exception as e:
            logging.error(f"Bot polling error: {e}")
            time.sleep(10)

if __name__ == "__main__":
    logging.info("Starting bot...")
    run_bot()