import os
import asyncio
import random
import time
import shutil
import pyrogram
import hashlib 
from pyrogram import Client, filters, enums
from pyrogram.errors import (
    FloodWait, UserIsBlocked, InputUserDeactivated, UserAlreadyParticipant,
    InviteHashExpired, UsernameNotOccupied, AuthKeyUnregistered, UserDeactivated, UserDeactivatedBan
)
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message, CallbackQuery, InputMediaPhoto
from config import API_ID, API_HASH, ERROR_MESSAGE
from database.db import db
import math
from logger import LOGGER
logger = LOGGER(__name__)
FREE_LIMIT_SIZE = 2 * 1024 * 1024 * 1024
FREE_LIMIT_DAILY = 10
class script(object):
   
    START_TXT = """<b>👋 Hello {},</b>

<b>Welcome to Save Restricted Bot.</b>
<i>Send a Telegram post link to save content.</i>

<b>Choose an option below:</b>"""
    HELP_TXT = """<b>📚 Help</b>

<b>Public posts</b>
• Send a public post link.

<b>Private/restricted posts</b>
• Use <code>/login</code> first.
• Then send the post link.

<b>Batch</b>
• Send a range like: <code>https://t.me/channel/100-110</code>

<b>Limits (free)</b>
• 10 files / 24 hours
• 2GB per file"""
    ABOUT_TXT = """<b>ℹ️ About</b>

<b>Save Restricted Bot</b>
• Save Telegram posts/media by link
• Supports public and private content (after login)
• Custom caption and thumbnail settings"""
    PREMIUM_TEXT = """<b>💎 Premium</b>

<b>Plan status and benefits</b>
• Unlimited daily saves
• Larger file support
• Faster processing

<i>Use /myplan to view your current plan.</i>"""
    PROGRESS_BAR = """\
<b>⚙️ 𝗙𝗜𝗟𝗘 𝗣𝗥𝗢𝗖𝗘𝗦𝗦𝗜𝗡𝗚</b>
<blockquote>
<b>📁 File:</b> <code>{file_name}</code>
<b>📦 Size:</b> <code>{total}</code>
</blockquote>

<b>{step1}</b>
<b>{step2}</b>

<blockquote>
<b>[{bar}] {percentage:.1f}%</b>
<b>📥 Downloaded:</b> <code>{downloaded}</code>
<b>📤 Uploaded:</b> <code>{uploaded}</code>
</blockquote>

<blockquote>
<b>🚀 Speed:</b> <code>{speed}</code>
<b>⏱ Elapsed:</b> <code>{elapsed}</code>
<b>⏳ ETA:</b> <code>{eta}</code>
<b>🧠 RAM Used:</b> <code>{memory}</code>
<b>💾 Storage:</b> <code>{disk_free} free / {disk_total}</code>
</blockquote>
<i>{status_line}</i>
"""
    CAPTION = """{file_name}"""
    LIMIT_REACHED = """<b>🚫 Daily Limit Exceeded</b>
<b>Your 10 free saves for today have been used.</b>
<i>Quota resets automatically after 24 hours from first download.</i>
"""
    SIZE_LIMIT = """<b>⚠️ File Size Exceeded</b>
<b>Free tier limited to 2GB per file.</b>
"""
def humanbytes(size):
    if not size:
        return "0 B"
    power = 2**10
    n = 0
    Dic_powerN = {0: ' ', 1: 'K', 2: 'M', 3: 'G', 4: 'T'}
    while size > power:
        size /= power
        n += 1
    return str(round(size, 2)) + " " + Dic_powerN[n] + 'B'

def TimeFormatter(milliseconds: int) -> str:
    seconds, milliseconds = divmod(int(milliseconds), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    tmp = ((str(days) + "d, ") if days else "") + \
        ((str(hours) + "h, ") if hours else "") + \
        ((str(minutes) + "m, ") if minutes else "") + \
        ((str(seconds) + "s, ") if seconds else "")
    return tmp[:-2] if tmp else "0s"

def get_memory_usage():
    # Best-effort current RSS memory usage (Linux).
    try:
        with open("/proc/self/status", "r") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    return humanbytes(kb * 1024)
    except Exception:
        pass
    try:
        import resource
        # ru_maxrss is KB on Linux (peak). Fallback only.
        kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if kb:
            return humanbytes(int(kb) * 1024)
    except Exception:
        pass
    return "N/A"

def get_disk_usage(path="."):
    try:
        usage = shutil.disk_usage(path)
        return humanbytes(usage.free), humanbytes(usage.total)
    except Exception:
        return "N/A", "N/A"

class batch_temp(object):
    IS_BATCH = {}

def get_message_type(msg):
    if getattr(msg, 'document', None): return "Document"
    if getattr(msg, 'video', None): return "Video"
    if getattr(msg, 'photo', None): return "Photo"
    if getattr(msg, 'audio', None): return "Audio"
    if getattr(msg, 'text', None): return "Text"
    return None

def _cancel_markup():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel Task", callback_data="cancel_task")]])

async def downstatus(client, statusfile, message, chat):
    while not os.path.exists(statusfile):
        await asyncio.sleep(2)
    while os.path.exists(statusfile):
        try:
            with open(statusfile, "r", encoding='utf-8') as downread:
                txt = downread.read()
            if txt.strip():
                await client.edit_message_text(chat, message.id, txt, reply_markup=_cancel_markup(), parse_mode=enums.ParseMode.HTML)
            await asyncio.sleep(4)
        except:
            await asyncio.sleep(4)

async def upstatus(client, statusfile, message, chat):
    while not os.path.exists(statusfile):
        await asyncio.sleep(2)
    while os.path.exists(statusfile):
        try:
            with open(statusfile, "r", encoding='utf-8') as upread:
                txt = upread.read()
            if txt.strip():
                await client.edit_message_text(chat, message.id, txt, reply_markup=_cancel_markup(), parse_mode=enums.ParseMode.HTML)
            await asyncio.sleep(4)
        except:
            await asyncio.sleep(4)

def progress(current, total, message, type):
    if batch_temp.IS_BATCH.get(message.from_user.id):
        raise Exception("Cancelled")
    if not hasattr(progress, "cache"):
        progress.cache = {}
    if not hasattr(progress, "start_time"):
        progress.start_time = {}
    if not hasattr(progress, "meta"):
        progress.meta = {}
   
    now = time.time()
    task_id = f"{message.id}{type}"
    last_time = progress.cache.get(task_id, 0)
   
    if task_id not in progress.start_time:
        progress.start_time[task_id] = now
       
    if (now - last_time) > 3 or current == total:
        try:
            percentage = (current * 100 / total) if total else 0
            elapsed_seconds = now - progress.start_time[task_id]
            speed = current / elapsed_seconds if elapsed_seconds > 0 else 0
            eta = (total - current) / speed if speed > 0 else 0
           
            filled_length = int(percentage / 10)
            filled_length = max(0, min(10, filled_length))
            bar = '▰' * filled_length + '▱' * (10 - filled_length)
           
            total_str = humanbytes(total)
            current_str = humanbytes(current)
            meta = progress.meta.get(message.id, {})
            file_name = meta.get("name", "Processing file")
            disk_free, disk_total = get_disk_usage(".")
            mem = get_memory_usage()

            if type == "down":
                step1 = "⬇️ 𝗦𝘁𝗲𝗽 𝟭/𝟮: Downloading..."
                step2 = "⏳ 𝗦𝘁𝗲𝗽 𝟮/𝟮: Upload pending"
                downloaded = f"{current_str} / {total_str}"
                uploaded = f"0 B / {total_str}"
                status_line = "Fetching file from source..."
                speed_str = f"{humanbytes(speed)}/s"
            else:
                download_time = meta.get("download_time", "-")
                step1 = f"✅ 𝗦𝘁𝗲𝗽 𝟭/𝟮: Download complete ({download_time})"
                step2 = "⬆️ 𝗦𝘁𝗲𝗽 𝟮/𝟮: Uploading..."
                downloaded = f"{total_str} / {total_str}"
                uploaded = f"{current_str} / {total_str}"
                status_line = "Sending file to Telegram..."
                speed_str = f"{humanbytes(speed)}/s"
           
            status = script.PROGRESS_BAR.format(
                file_name=file_name,
                status_line=status_line,
                step1=step1,
                step2=step2,
                bar=bar,
                percentage=percentage,
                downloaded=downloaded,
                uploaded=uploaded,
                total=total_str,
                speed=speed_str,
                elapsed=TimeFormatter(elapsed_seconds * 1000),
                eta=TimeFormatter(eta * 1000),
                memory=mem,
                disk_free=disk_free,
                disk_total=disk_total
            )
           
            with open(f'{message.id}{type}status.txt', "w", encoding='utf-8') as fileup:
                fileup.write(status)
               
            progress.cache[task_id] = now
           
            if current == total:
                if type == "down":
                    progress.meta.setdefault(message.id, {})["download_time"] = TimeFormatter(elapsed_seconds * 1000)
                progress.start_time.pop(task_id, None)
                progress.cache.pop(task_id, None)
        except:
            pass
def _home_markup():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Settings", callback_data="settings_btn"), InlineKeyboardButton("Help", callback_data="help_btn")],
    ])

@Client.on_message(filters.command(["start"]))
async def send_start(client: Client, message: Message):
    if not await db.is_user_exist(message.from_user.id):
        await db.add_user(message.from_user.id, message.from_user.first_name)
    bot = await client.get_me()
    await client.send_message(
        chat_id=message.chat.id,
        text=script.START_TXT.format(message.from_user.first_name or "User"),
        reply_markup=_home_markup(),
        reply_to_message_id=message.id,
        parse_mode=enums.ParseMode.HTML
    )
@Client.on_message(filters.command(["help"]))
async def send_help(client: Client, message: Message):
    buttons = [[InlineKeyboardButton("Close", callback_data="close_btn")]]
    await client.send_message(
        chat_id=message.chat.id,
        text=script.HELP_TXT,
        reply_markup=InlineKeyboardMarkup(buttons),
        parse_mode=enums.ParseMode.HTML
    )
@Client.on_message(filters.command(["plan", "premium"]))
async def send_plan(client: Client, message: Message):
    buttons = [[InlineKeyboardButton("Close", callback_data="close_btn")]]
    await client.send_message(
        chat_id=message.chat.id,
        text=script.PREMIUM_TEXT,
        reply_markup=InlineKeyboardMarkup(buttons),
        parse_mode=enums.ParseMode.HTML
    )
@Client.on_message(filters.command(["cancel"]))
async def send_cancel(client: Client, message: Message):
    batch_temp.IS_BATCH[message.from_user.id] = True
    await message.reply_text("❌ Batch Process Cancelled Successfully.")
async def settings_panel(client, callback_query):
    """
    Renders the Settings Menu with professional layout.
    """
    user_id = callback_query.from_user.id
    is_premium = await db.check_premium(user_id)
    badge = "💎 Premium Member" if is_premium else "👤 Standard User"
   
    buttons = InlineKeyboardMarkup([
        [InlineKeyboardButton("Commands", callback_data="cmd_list_btn")],
        [InlineKeyboardButton("Usage Stats", callback_data="user_stats_btn")],
        [InlineKeyboardButton("Dump Chat", callback_data="dump_chat_btn")],
        [InlineKeyboardButton("Thumbnail", callback_data="thumb_btn"), InlineKeyboardButton("Caption", callback_data="caption_btn")],
        [InlineKeyboardButton("Back", callback_data="start_btn")]
    ])
   
    text = f"<b>⚙️ Settings Dashboard</b>\n\n<b>Account Status:</b> {badge}\n<b>User ID:</b> <code>{user_id}</code>\n\n<i>Customize and manage your bot preferences below for an optimized experience:</i>"
   
    try:
        await callback_query.edit_message_text(
            text=text,
            reply_markup=buttons,
            parse_mode=enums.ParseMode.HTML
        )
    except Exception:
        await callback_query.message.reply_text(
            text=text,
            reply_markup=buttons,
            parse_mode=enums.ParseMode.HTML
        )
@Client.on_message(filters.text & filters.private & ~filters.regex("^/"))
async def save(client: Client, message: Message):
    if "https://t.me/" in message.text:
       
        is_limit_reached = await db.check_limit(message.from_user.id)
        if is_limit_reached:
            return await message.reply_text(
                script.LIMIT_REACHED,
                parse_mode=enums.ParseMode.HTML
            )
       
        if batch_temp.IS_BATCH.get(message.from_user.id) == False:
            return await message.reply_text("<b>⚠️ A Task is Currently Processing.</b>\n<i>Please wait for completion or use /cancel to stop.</i>", parse_mode=enums.ParseMode.HTML)
        datas = message.text.split("/")
        temp = datas[-1].replace("?single", "").split("-")
        fromID = int(temp[0].strip())
        try:
            toID = int(temp[1].strip())
        except:
            toID = fromID
        batch_temp.IS_BATCH[message.from_user.id] = False
        is_private_link = "https://t.me/c/" in message.text
        is_batch = "https://t.me/b/" in message.text
        is_public_link = not is_private_link and not is_batch
        for msgid in range(fromID, toID + 1):
           
            if batch_temp.IS_BATCH.get(message.from_user.id):
                break
           
            if is_public_link:
                username = datas[3]
                try:
                    await client.copy_message(
                        chat_id=message.chat.id,
                        from_chat_id=username,
                        message_id=msgid,
                        reply_to_message_id=message.id
                    )
                    await db.add_traffic(message.from_user.id)
                    await asyncio.sleep(1)
                    continue
                except Exception as e:
                    pass
            user_data = await db.get_session(message.from_user.id)
            if user_data is None:
                await message.reply(
                    "<b>🔒 Authentication Required</b>\n\n"
                    "<i>Access to this content requires login.</i>\n"
                    "<i>Use /login to securely authorize your account.</i>",
                    parse_mode=enums.ParseMode.HTML
                )
                batch_temp.IS_BATCH[message.from_user.id] = True
                return
            try:
                acc = Client(
                    "saverestricted",
                    session_string=user_data,
                    api_hash=API_HASH,
                    api_id=API_ID,
                    in_memory=True,
                    max_concurrent_transmissions=10
                )
                await acc.connect()
            except Exception as e:
                batch_temp.IS_BATCH[message.from_user.id] = True
                return await message.reply(f"<b>❌ Authentication Failed</b>\n\n<i>Your session may have expired. Please /logout and /login again.</i>\n<code>{e}</code>", parse_mode=enums.ParseMode.HTML)
            if is_private_link:
                chatid = int("-100" + datas[4])
                await handle_restricted_content(client, acc, message, chatid, msgid)
            elif is_batch:
                username = datas[4]
                await handle_restricted_content(client, acc, message, username, msgid)
            else:
                username = datas[3]
                await handle_restricted_content(client, acc, message, username, msgid)
            await asyncio.sleep(2)
        batch_temp.IS_BATCH[message.from_user.id] = True
def apply_word_rules(text, delete_words=None, replace_words=None):
    """Apply user-configured delete/replace word rules."""
    if not text:
        return ""
    result = str(text)
    for target, replacement in (replace_words or {}).items():
        if target:
            result = result.replace(target, str(replacement))
    for word in (delete_words or []):
        if word:
            result = result.replace(word, "")
    return result

def _display_name(msg, msg_type):
    try:
        if msg_type == "Document" and msg.document:
            return msg.document.file_name or "Document"
        if msg_type == "Video" and msg.video:
            return msg.video.file_name or "Video"
        if msg_type == "Audio" and msg.audio:
            return msg.audio.file_name or "Audio"
        if msg_type == "Photo":
            return "Photo"
    except Exception:
        pass
    return "File"

def _processing_ui(file_name, step1, step2, downloaded, uploaded, total, elapsed, memory, disk_free, disk_total, status_line, speed="-", eta="-", bar="▱▱▱▱▱▱▱▱▱▱", percentage=0.0):
    return (
        f"<b>⚙️ 𝗙𝗜𝗟𝗘 𝗣𝗥𝗢𝗖𝗘𝗦𝗦𝗜𝗡𝗚</b>\n"
        f"<blockquote>"
        f"<b>📁 File:</b> <code>{file_name}</code>\n"
        f"<b>📦 Size:</b> <code>{total}</code>"
        f"</blockquote>\n\n"
        f"<b>{step1}</b>\n"
        f"<b>{step2}</b>\n\n"
        f"<blockquote>"
        f"<b>[{bar}] {percentage:.1f}%</b>\n"
        f"<b>📥 Downloaded:</b> <code>{downloaded}</code>\n"
        f"<b>📤 Uploaded:</b> <code>{uploaded}</code>"
        f"</blockquote>\n\n"
        f"<blockquote>"
        f"<b>🚀 Speed:</b> <code>{speed}</code>\n"
        f"<b>⏱ Elapsed:</b> <code>{elapsed}</code>\n"
        f"<b>⏳ ETA:</b> <code>{eta}</code>\n"
        f"<b>🧠 RAM Used:</b> <code>{memory}</code>\n"
        f"<b>💾 Storage:</b> <code>{disk_free} free / {disk_total}</code>"
        f"</blockquote>\n"
        f"<i>{status_line}</i>"
    )

async def handle_restricted_content(client: Client, acc, message: Message, chat_target, msgid):
    try:
        msg: Message = await acc.get_messages(chat_target, msgid)
    except Exception as e:
        logger.error(f"Error fetching message: {e}")
        return
    if msg.empty:
        return
   
    msg_type = get_message_type(msg)
    if not msg_type:
        return
    file_size = 0
    if msg_type == "Document": file_size = msg.document.file_size
    elif msg_type == "Video": file_size = msg.video.file_size
    elif msg_type == "Audio": file_size = msg.audio.file_size
   
    if file_size > FREE_LIMIT_SIZE:
        if not await db.check_premium(message.from_user.id):
            await client.send_message(
                message.chat.id,
                script.SIZE_LIMIT,
                parse_mode=enums.ParseMode.HTML
            )
            return
    if msg_type == "Text":
        try:
            await client.send_message(message.chat.id, msg.text, entities=msg.entities, parse_mode=enums.ParseMode.HTML)
            return
        except:
            return
    await db.add_traffic(message.from_user.id)

    file_name = _display_name(msg, msg_type)
    total_str = humanbytes(file_size) if file_size else "Unknown"
    disk_free, disk_total = get_disk_usage(".")
    mem = get_memory_usage()
    overall_start = time.time()

    # store metadata for progress renderer
    if not hasattr(progress, "meta"):
        progress.meta = {}
    progress.meta[message.id] = {"name": file_name}

    smsg = await client.send_message(
        message.chat.id,
        _processing_ui(
            file_name=file_name,
            step1="⏳ 𝗦𝘁𝗲𝗽 𝟭/𝟮: Download pending",
            step2="⏳ 𝗦𝘁𝗲𝗽 𝟮/𝟮: Upload pending",
            downloaded=f"0 B / {total_str}",
            uploaded=f"0 B / {total_str}",
            total=total_str,
            elapsed="0s",
            memory=mem,
            disk_free=disk_free,
            disk_total=disk_total,
            speed="-",
            eta="-",
            bar="▱▱▱▱▱▱▱▱▱▱",
            percentage=0.0,
            status_line="Preparing file..."
        ),
        reply_to_message_id=message.id,
        reply_markup=_cancel_markup(),
        parse_mode=enums.ParseMode.HTML
    )
   
    temp_dir = f"downloads/{message.id}"
    if not os.path.exists(temp_dir): os.makedirs(temp_dir)

    down_task = asyncio.create_task(downstatus(client, f'{message.id}downstatus.txt', smsg, message.chat.id))
    try:
        try:
            await smsg.edit_text(
                _processing_ui(
                    file_name=file_name,
                    step1="⬇️ 𝗦𝘁𝗲𝗽 𝟭/𝟮: Downloading...",
                    step2="⏳ 𝗦𝘁𝗲𝗽 𝟮/𝟮: Upload pending",
                    downloaded=f"0 B / {total_str}",
                    uploaded=f"0 B / {total_str}",
                    total=total_str,
                    elapsed=TimeFormatter((time.time() - overall_start) * 1000),
                    memory=get_memory_usage(),
                    disk_free=get_disk_usage(".")[0],
                    disk_total=get_disk_usage(".")[1],
                    speed="-",
                    eta="-",
                    bar="▱▱▱▱▱▱▱▱▱▱",
                    percentage=0.0,
                    status_line="Fetching file from source..."
                ),
                reply_markup=_cancel_markup(),
                parse_mode=enums.ParseMode.HTML
            )
        except Exception:
            pass

        file = await acc.download_media(
            msg,
            file_name=f"{temp_dir}/",
            progress=progress,
            progress_args=[message, "down"]
        )
       
        download_elapsed = TimeFormatter((time.time() - overall_start) * 1000)
        progress.meta.setdefault(message.id, {})["download_time"] = download_elapsed
    except Exception as e:
        down_task.cancel()
        if os.path.exists(f'{message.id}downstatus.txt'):
            try: os.remove(f'{message.id}downstatus.txt')
            except: pass
        if batch_temp.IS_BATCH.get(message.from_user.id) or "Cancelled" in str(e):
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            return await smsg.edit("❌ **Task Cancelled**")
        if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
        return await smsg.edit(f"❌ <b>Download Failed</b>\n<code>{e}</code>", parse_mode=enums.ParseMode.HTML)
    finally:
        down_task.cancel()
        if os.path.exists(f'{message.id}downstatus.txt'):
            try: os.remove(f'{message.id}downstatus.txt')
            except: pass

    # Download complete -> show transition before upload starts
    disk_free, disk_total = get_disk_usage(".")
    mem = get_memory_usage()
    downloaded_size = humanbytes(os.path.getsize(file)) if file and os.path.exists(file) else (total_str if file_size else "Unknown")
    if not file_size:
        total_str = downloaded_size
    try:
        await smsg.edit_text(
            _processing_ui(
                file_name=os.path.basename(file) if file else file_name,
                step1=f"✅ 𝗦𝘁𝗲𝗽 𝟭/𝟮: Download complete ({download_elapsed})",
                step2="⬆️ 𝗦𝘁𝗲𝗽 𝟮/𝟮: Upload starting...",
                downloaded=f"{downloaded_size} / {total_str}",
                uploaded=f"0 B / {total_str}",
                total=total_str,
                elapsed=TimeFormatter((time.time() - overall_start) * 1000),
                memory=mem,
                disk_free=disk_free,
                disk_total=disk_total,
                speed="-",
                eta="-",
                bar="▰▰▰▰▰▰▰▰▰▰",
                percentage=100.0,
                status_line="Download complete. Preparing upload..."
            ),
            reply_markup=_cancel_markup(),
            parse_mode=enums.ParseMode.HTML
        )
    except Exception:
        pass

    up_task = asyncio.create_task(upstatus(client, f'{message.id}upstatus.txt', smsg, message.chat.id))
    try:
        ph_path = None
        thumb_id = await db.get_thumbnail(message.from_user.id)
       
        if thumb_id:
            try:
                ph_path = await client.download_media(thumb_id, file_name=f"{temp_dir}/custom_thumb.jpg")
            except Exception as e:
                logger.error(f"Failed to download custom thumb: {e}")
        if not ph_path:
            try:
                if msg_type == "Video" and msg.video.thumbs:
                    ph_path = await acc.download_media(msg.video.thumbs[0].file_id, file_name=f"{temp_dir}/thumb.jpg")
                elif msg_type == "Document" and msg.document.thumbs:
                    ph_path = await acc.download_media(msg.document.thumbs[0].file_id, file_name=f"{temp_dir}/thumb.jpg")
            except:
                pass
        # Apply user's delete/replace word rules and custom caption/thumbnail
        delete_words = await db.get_delete_words(message.from_user.id)
        replace_words = await db.get_replace_words(message.from_user.id)
        file_size = humanbytes(os.path.getsize(file)) if file and os.path.exists(file) else (humanbytes(file_size) if file_size else "0 B")
        orig_name = os.path.basename(file) if file else "File"
        final_name = apply_word_rules(orig_name, delete_words, replace_words)
        if file and final_name and final_name != orig_name:
            new_file = os.path.join(os.path.dirname(file), final_name)
            try:
                os.rename(file, new_file)
                file = new_file
            except Exception as e:
                logger.warning(f"Could not rename file: {e}")

        custom_caption = await db.get_caption(message.from_user.id)
        if custom_caption:
            final_caption = custom_caption.format(filename=final_name, size=file_size)
        else:
            final_caption = final_name
            if msg.caption:
                source_caption = apply_word_rules(msg.caption, delete_words, replace_words)
                if source_caption.strip():
                    final_caption += f"\n\n{source_caption}"
        final_caption = apply_word_rules(final_caption, delete_words, replace_words).strip()

        if msg_type == "Document":
            await client.send_document(message.chat.id, file, thumb=ph_path, caption=final_caption, progress=progress, progress_args=[message, "up"])
        elif msg_type == "Video":
            await client.send_video(message.chat.id, file, duration=msg.video.duration, width=msg.video.width, height=msg.video.height, thumb=ph_path, caption=final_caption, progress=progress, progress_args=[message, "up"])
        elif msg_type == "Audio":
            await client.send_audio(message.chat.id, file, thumb=ph_path, caption=final_caption, progress=progress, progress_args=[message, "up"])
        elif msg_type == "Photo":
            await client.send_photo(message.chat.id, file, caption=final_caption)

        total_elapsed = TimeFormatter((time.time() - overall_start) * 1000)
        disk_free, disk_total = get_disk_usage(".")
        mem = get_memory_usage()
        try:
            await smsg.edit_text(
                _processing_ui(
                    file_name=os.path.basename(file) if file else file_name,
                    step1=f"✅ 𝗦𝘁𝗲𝗽 𝟭/𝟮: Download complete ({download_elapsed})",
                    step2=f"✅ 𝗦𝘁𝗲𝗽 𝟮/𝟮: Upload complete ({total_elapsed})",
                    downloaded=f"{downloaded_size} / {total_str}",
                    uploaded=f"{downloaded_size} / {total_str}",
                    total=total_str,
                    elapsed=total_elapsed,
                    memory=mem,
                    disk_free=disk_free,
                    disk_total=disk_total,
                    speed="Done",
                    eta="0s",
                    bar="▰▰▰▰▰▰▰▰▰▰",
                    percentage=100.0,
                    status_line="✅ File processed successfully."
                ),
                parse_mode=enums.ParseMode.HTML
            )
        except Exception:
            pass
        await asyncio.sleep(2)
       
    except Exception as e:
         await smsg.edit(f"❌ <b>Upload Failed</b>\n<code>{e}</code>", parse_mode=enums.ParseMode.HTML)
    finally:
        up_task.cancel()
        if os.path.exists(f'{message.id}upstatus.txt'):
            try: os.remove(f'{message.id}upstatus.txt')
            except: pass
        # cleanup progress meta/cache for this message
        try:
            if hasattr(progress, "meta"):
                progress.meta.pop(message.id, None)
        except:
            pass
    if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
    try:
        await client.delete_messages(message.chat.id, [smsg.id])
    except:
        pass
@Client.on_callback_query()
async def button_callbacks(client: Client, callback_query: CallbackQuery):
    data = callback_query.data
    message = callback_query.message
    if not message:
        return
    if data == "settings_btn":
        await settings_panel(client, callback_query)
    elif data == "help_btn":
        buttons = [[InlineKeyboardButton("Back", callback_data="start_btn")]]
        await callback_query.edit_message_text(
            script.HELP_TXT,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode=enums.ParseMode.HTML
        )
  
    elif data == "about_btn":
        buttons = [[InlineKeyboardButton("Back", callback_data="start_btn")]]
        await callback_query.edit_message_text(
            script.ABOUT_TXT,
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode=enums.ParseMode.HTML
        )
    elif data == "start_btn":
        await callback_query.edit_message_text(
            script.START_TXT.format(callback_query.from_user.first_name or "User"),
            reply_markup=_home_markup(),
            parse_mode=enums.ParseMode.HTML
        )
    elif data == "close_btn":
        await message.delete()
    elif data == "cancel_task":
        batch_temp.IS_BATCH[callback_query.from_user.id] = True
        try:
            await callback_query.answer("Cancelling...", show_alert=False)
            await message.edit_text("❌ <b>Task Cancel Requested</b>\n<i>Stopping current process...</i>", parse_mode=enums.ParseMode.HTML)
        except Exception:
            await callback_query.answer("Cancel requested", show_alert=False)
        return
    elif data in ["cmd_list_btn", "user_stats_btn", "dump_chat_btn", "thumb_btn", "caption_btn", "del_words_btn", "repl_words_btn"]:
        pass
    await callback_query.answer()
