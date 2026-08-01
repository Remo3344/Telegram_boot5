import os
import logging
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# إعداد السجلات لمراقبة عمل البوت
logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# استدعاء التوكن بشكل آمن من إعدادات الاستضافة
TOKEN = os.environ.get('TOKEN')

# تخزين البيانات في ذاكرة السيرفر
user_roles = {}
group_settings = {}  
muted_users = {}     # لتخزين المعرفات المكتومة { chat_id: [user_ids] }
warns_count = {}     # لتخزين الإنذارات { chat_id: { user_id: عدد_الإنذارات } }

# قائمة الرتب المتاحة
ROLES_LIST = ["عضو", "مميز", "ادمن", "مدير", "منشى", "منشى اساسي", "مطور", "مطور ثانوي", "مطور اساسي", "المالك"]

# قائمة الإداريين المسموح لهم بمعاقبة الأعضاء
ADMIN_ROLES = ["المالك", "مطور اساسي", "مطور", "مطور ثانوي", "منشى اساسي", "منشى", "مدير", "ادمن"]

# قائمة الأقفال المتاحة في البوت
LOCKS_LIST = ["المتحركات", "الملصقات", "الروابط", "التعديل", "التحويل", "الصور", "الفيديوهات", "التسجيلات الصوتيه"]

# أمر الترحيب الأساسي /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 أهلاً بك في بوت الإدارة والحماية المتكامل الخاص بك!\n\n"
        "قم برفع البوت مشرفاً في المجموعة بصلاحيات كاملة، ثم استخدم الأوامر النصية للتحكم بالرتب والأقفال والعقوبات.\n\n"
        "📋 أرسل كلمة (الاوامر) داخل المجموعة لعرض دليل التحكم الكامل."
    )

# معالجة الرسائل النصية والوسائط (الرتب، الأقفال، العقوبات، الإنذارات، الحماية)
async def handle_group_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return

    chat_id = update.effective_chat.id
    user_id = update.message.from_user.id
    user_name = update.message.from_user.first_name
    
    # تهيئة الإعدادات إذا لم تكن موجودة
    if chat_id not in group_settings:
        group_settings[chat_id] = {lock: False for lock in LOCKS_LIST}
    if chat_id not in muted_users:
        muted_users[chat_id] = []
    if chat_id not in warns_count:
        warns_count[chat_id] = {}

    message_text = ""
    if update.message.text:
        message_text = update.message.text.strip()

    # فحص رتبة الشخص الذي يرسل الأمر الحالي
    sender_role = user_roles.get(chat_id, {}).get(user_id, "عضو")

    # --- 1. فحص إذا كان العضو مكتوماً (حذف رسائله فوراً) ---
    if user_id in muted_users[chat_id] and sender_role not in ADMIN_ROLES:
        await update.message.delete()
        return

    # --- 2. أمر عرض حساب المالك المطور (عند كتابة: المالك أو حساب المالك أو مطور البوت) ---
    if message_text in ["المالك", "حساب المالك", "مطور البوت"]:
        bot_info = await context.bot.get_me()
        owner_text = (
            "👑 **معلومات مالك ومطور هذا البوت الأساسي:**\n\n"
            f"👤 **الاسم:** [{user_name}](tg://user?id={user_id})\n"
            f"🆔 **الأيدي الرقمي:** `{user_id}`\n"
            f"⚙️ **البوت النشط:** @{bot_info.username}\n\n"
            "مرحباً بك! يمكنك الضغط على الاسم أعلاه للتواصل المباشر مع المالك لأي استفسار."
        )
        await update.message.reply_text(owner_text, parse_mode="Markdown")
        return

    # --- 3. أمر عرض أيدي العضو نفسه ---
    if message_text in ["ايدي", "ايديات"]:
        user_info_text = (
            "📌 **معلومات حسابك الشخصي:**\n\n"
            f"👤 **الاسم:** [{user_name}](tg://user?id={user_id})\n"
            f"🆔 **الأيدي:** `{user_id}`\n"
            f"👮‍♂️ **رتبتك بالبوت:** {sender_role}"
        )
        await update.message.reply_text(user_info_text, parse_mode="Markdown")
        return

    # --- 4. عرض قائمة الأوامر ---
    if message_text == "الاوامر":
        commands_text = (
            "📋 **أوامر البوت الكاملة (بدون رموز):**\n\n"
            "👮‍♂️ **نظام الرتب (بالرد على العضو):**\n"
            "🔹 رفع [اسم الرتبة]\n"
            "🔹 تنزيل (لمسح رتبة العضو)\n\n"
            "⛔ **نظام العقوبات (بالرد على العضو للمشرفين):**\n"
            "🔹 انذار (يعطي العضو إنذاراً، وعند الـ 5 ينحظر تلقائياً)\n"
            "🔹 حذف الانذارات (لتصفير إنذارات العضو)\n"
            "🔹 طرد (لإخراج العضو ويمكنه العودة برابط)\n"
            "🔹 حظر (لطرد العضو ومنعه من الدخول نهائياً)\n"
            "🔹 الغاء الحظر (للسماح للعضو المحظور بالعودة)\n"
            "🔹 كتم / الغاء الكتم\n\n"
            "🔒 **نظام الحماية والأقفال (تكتب في المجموعة):**\n"
            "🔹 قفل / فتح [المتحركات / الملصقات / الروابط / التعديل / التحويل / الصور / الفيديوهات / التسجيلات الصوتيه]\n\n"
            "👑 **أوامر عامة:**\n"
            "🔹 اكتب (المالك) لعرض حساب مالك ومطور البوت الأساسي."
        )
        await update.message.reply_text(commands_text, parse_mode="Markdown")
        return

    # --- 5. معالجة أوامر القفل والفتح (للمشرفين فقط) ---
    if (message_text.startswith("قفل ") or message_text.startswith("فتح ")) and sender_role in ADMIN_ROLES:
        status = message_text.startswith("قفل ")
        lock_item = message_text.replace("قفل ", "").replace("فتح ", "").strip()
        
        if lock_item in LOCKS_LIST:
            group_settings[chat_id][lock_item] = status
            action = "🔒 تم قفل" if status else "🔓 تم فتح"
            await update.message.reply_text(f"{action} **{lock_item}** بنجاح في المجموعة.", parse_mode="Markdown")
        return

    # --- 6. معالجة أوامر رفع وتنزيل الرتب (بالرد) ---
    if message_text.startswith("رفع ") and sender_role in ADMIN_ROLES:
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ عذراً، يجب إرسال الأمر بالرد على رسالة العضو.")
            return
        target_user = update.message.reply_to_message.from_user
        requested_role = message_text.replace("رفع ", "").strip()
        if requested_role in ROLES_LIST:
            if chat_id not in user_roles:
                user_roles[chat_id] = {}
            user_roles[chat_id][target_user.id] = requested_role
            await update.message.reply_text(f"✅ تم رفع العضو [{target_user.first_name}](tg://user?id={target_user.id}) إلى رتبة **{requested_role}** بنجاح!", parse_mode="Markdown")
        return

    if message_text == "تنزيل" and sender_role in ADMIN_ROLES:
        if not update.message.reply_to_message:
            await update.message.reply_text("❌ عذراً، يجب إرسال الأمر بالرد على رسالة العضو.")
            return
        target_user = update.message.reply_to_message.from_user
        if chat_id in user_roles and target_user.id in user_roles[chat_id]:
            old_role = user_roles[chat_id].pop(target_user.id)
            await update.message.reply_text(f"🔻 تم تنزيل العضو [{target_user.first_name}](tg://user?id={target_user.id}) إلى عضو عادي.", parse_mode="Markdown")
        return

    # --- 7. نظام العقوبات والإنذارات بالرد على الرسالة ---
    if not update.message.reply_to_message:
        return

    target_member = update.message.reply_to_message.from_user
    
    if sender_role in ADMIN_ROLES:
        # نظام الإنذارات
        if message_text == "انذار":
            target_role = user_roles.get(chat_id, {}).get(target_member.id, "عضو")
            if target_role in ADMIN_ROLES:
                await update.message.reply_text("❌ لا يمكنك إعطاء إنذار لمشرف أو مطور في البوت.")
                return

            current_warns = warns_count[chat_id].get(target_member.id, 0) + 1
            warns_count[chat_id][target_member.id] = current_warns

            if current_warns >= 5:
                try:
                    await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_member.id)
                    warns_count[chat_id].pop(target_member.id, None)
                    await update.message.reply_text(f"🚷 العضو [{target_member.first_name}](tg://user?id={target_member.id}) حصل على الإنذار الخامس (5/5) وتم حظره تلقائياً من المجموعة!", parse_mode="Markdown")
                except Exception:
                    await update.message.reply_text("❌ فشل الحظر التلقائي، تأكد من صلاحيات البوت كمشرف.")
            else:
                await update.message.reply_text(f"⚠️ تم توجيه إنذار للعضو [{target_member.first_name}](tg://user?id={target_member.id})\nعدد إنذاراته الآن: ({current_warns}/5)\nعند الوصول لـ 5 إنذارات سيتم الحظر تلقائياً.", parse_mode="Markdown")

        # إلغاء وحذف الإنذارات
        elif message_text == "حذف الانذارات":
            if target_member.id in warns_count[chat_id]:
                warns_count[chat_id].pop(target_member.id)
                await update.message.reply_text(f"✅ تم تصفير وحذف جميع إنذارات العضو [{target_member.first_name}](tg://user?id={target_member.id}) بنجاح.", parse_mode="Markdown")
            else:
                await update.message.reply_text("ℹ️ العضو لا يملك أي إنذارات مسبقة لتصفيرها.")

        # أمر الطرد برابط
        elif message_text == "طرد":
            try:
                await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_member.id)
                await context.bot.unban_chat_member(chat_id=chat_id, user_id=target_member.id)
                await update.message.reply_text(f"🚪 تم طرد العضو [{target_member.first_name}](tg://user?id={target_member.id}) من المجموعة بنجاح.", parse_mode="Markdown")
            except Exception:
                await update.message.reply_text("❌ فشل الطرد، تأكد من صلاحيات البوت.")

        # أمر الحظر النهائي
        elif message_text == "حظر":
            try:
                await context.bot.ban_chat_member(chat_id=chat_id, user_id=target_member.id)
                await update.message.reply_text(f"🚷 تم حظر العضو [{target_member.first_name}](tg://user?id={target_member.id}) وطرده نهائياً بنجاح.", parse_mode="Markdown")
            except Exception:
                await update.message.reply_text("❌ فشل الحظر، تأكد من صلاحيات البوت.")
        
        # أمر إلغاء الحظر
        elif message_text == "الغاء الحظر":
            try:
                await context.bot.unban_c
