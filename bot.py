import qrcode
import re
import os
import threading
import random
import sqlite3
from io import BytesIO
from datetime import datetime
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ========== FLASK ==========
flask_app = Flask(__name__)

@flask_app.route('/')
def home():
    return "Bot running", 200

def run_flask():
    flask_app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))

threading.Thread(target=run_flask, daemon=True).start()

# ========== CONFIG ==========
BOT_TOKEN = "8104153022:AAEinDQwqKr6hJl8GvpL3jYlg9MUAzYCzEU"
OWNER_ID = 8651588471

ADMINS = [OWNER_ID]
UPI_CONFIG = {}

conn = sqlite3.connect('/tmp/escrow.db', check_same_thread=False)
conn.execute('''CREATE TABLE IF NOT EXISTS deals (
    deal_id TEXT PRIMARY KEY,
    seller TEXT,
    buyer TEXT,
    details TEXT,
    amount REAL,
    status TEXT,
    seller_agreed INTEGER DEFAULT 0,
    buyer_agreed INTEGER DEFAULT 0,
    created_at TIMESTAMP
)''')
conn.commit()

def calculate_fee(amount):
    if amount <= 400: return 10
    elif amount <= 2000: return round(amount * 0.03)
    elif amount <= 5000: return round(amount * 0.035)
    else: return round(amount * 0.03)

def generate_qr(upi, name, amount):
    upi_string = f"upi://pay?pa={upi}&pn={name}&am={amount}&cu=INR"
    qr = qrcode.make(upi_string)
    bio = BytesIO()
    qr.save(bio, 'PNG')
    bio.seek(0)
    return bio

def is_admin(user_id):
    return user_id in ADMINS

app = Application.builder().token(BOT_TOKEN).build()

# ========== START ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if is_admin(user_id):
        msg = """
👑 OWNER/ADMIN PANEL

/addupi keyword upi name - Add UPI
/listupi - List UPIs
/addadmin id - Add admin
/listadmins - List admins
/approve deal_id - Approve payment
/reject deal_id - Reject payment
/release_done deal_id - Release payment

👨‍💻 @venom_xhere
"""
    else:
        msg = """
✅ VENOM ESCROW BOT

Form daalo group me:
seller: @username
buyer: @username
details: product
amount: 5000

agree VENOM_123456_789 - Agree to deal
/paid - Send payment screenshot

👨‍💻 @venom_xhere
"""
    await update.message.reply_text(msg)

# ========== ADMIN MANAGEMENT ==========
async def addadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    if len(context.args) < 1:
        await update.message.reply_text("/addadmin user_id")
        return
    try:
        uid = int(context.args[0])
        if uid not in ADMINS:
            ADMINS.append(uid)
            await update.message.reply_text(f"✅ Admin {uid} added!")
    except:
        await update.message.reply_text("Invalid ID!")

async def listadmins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    msg = "👑 ADMINS:\n"
    for aid in ADMINS:
        msg += f"• {aid}\n"
    await update.message.reply_text(msg)

# ========== UPI MANAGEMENT ==========
async def addupi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if len(context.args) < 3:
        await update.message.reply_text("/addupi keyword upi name\nExample: /addupi vansh vansh@okhdfcbank Vansh")
        return
    keyword = context.args[0].lower()
    upi = context.args[1]
    name = ' '.join(context.args[2:])
    UPI_CONFIG[keyword] = {"upi": upi, "name": name}
    await update.message.reply_text(f"✅ UPI added!\n{keyword} → {upi} ({name})")

async def listupi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not UPI_CONFIG:
        await update.message.reply_text("No UPI configured!")
        return
    msg = "💳 UPIs:\n"
    for k, v in UPI_CONFIG.items():
        msg += f"• {k} → {v['upi']}\n"
    await update.message.reply_text(msg)

# ========== FORM DETECTION ==========
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    
    text = update.message.text
    
    # Agree command
    if text.lower().startswith('agree'):
        parts = text.split()
        if len(parts) > 1:
            await process_agree(update, context, parts[1])
        else:
            await update.message.reply_text("Usage: agree DEAL_ID")
        return
    
    # Form detection
    seller_match = re.search(r'seller:\s*@?(\w+)', text, re.IGNORECASE)
    buyer_match = re.search(r'buyer:\s*@?(\w+)', text, re.IGNORECASE)
    amount_match = re.search(r'amount:\s*[₹]?(\d+)', text, re.IGNORECASE)
    details_match = re.search(r'details:\s*(.+)', text, re.IGNORECASE)
    
    if not seller_match or not buyer_match or not amount_match:
        return
    
    seller = seller_match.group(1)
    buyer = buyer_match.group(1)
    amount = float(amount_match.group(1))
    details = details_match.group(1) if details_match else "N/A"
    
    if amount < 10:
        await update.message.reply_text("Min amount ₹10")
        return
    
    # Generate simple Deal ID (VENOM_timestamp_random)
    deal_id = f"VENOM_{int(datetime.now().timestamp())}_{random.randint(100,999)}"
    fee = calculate_fee(amount)
    total = amount + fee
    
    conn.execute('INSERT INTO deals (deal_id, seller, buyer, details, amount, status, created_at) VALUES (?,?,?,?,?,?,?)',
                 (deal_id, seller, buyer, details, amount, 'pending', datetime.now()))
    conn.commit()
    
    msg = f"""
╔════════════════════════════════════════╗
║      🔥 VENOM ESCROW SERVICE 🔥        ║
╠════════════════════════════════════════╣
║  DEAL ID: {deal_id}
║  SELLER: @{seller}
║  BUYER: @{buyer}
║  DETAILS: {details}
║  AMOUNT: ₹{amount:,.0f}
║  FEE: ₹{fee:,.0f}
║  TOTAL: ₹{total:,.0f}
╚════════════════════════════════════════╝

⚠️ FEES IS NON-REFUNDABLE!

Type: agree {deal_id}

👨‍💻 @venom_xhere
"""
    
    await update.message.reply_text(msg)

# ========== AGREE ==========
async def process_agree(update: Update, context: ContextTypes.DEFAULT_TYPE, deal_id):
    username = update.effective_user.username
    
    deal = conn.execute('SELECT * FROM deals WHERE deal_id=?', (deal_id,)).fetchone()
    if not deal:
        await update.message.reply_text(f"❌ Deal {deal_id} not found!")
        return
    
    seller = deal[1]
    buyer = deal[2]
    
    if username not in [seller, buyer]:
        await update.message.reply_text(f"❌ You are not part of this deal!\nSeller: @{seller}\nBuyer: @{buyer}")
        return
    
    if deal[5] != 'pending':
        await update.message.reply_text(f"❌ Deal already {deal[5]}!")
        return
    
    if username == seller:
        if deal[6] == 1:
            await update.message.reply_text("✅ You already agreed!")
            return
        conn.execute('UPDATE deals SET seller_agreed=1 WHERE deal_id=?', (deal_id,))
        await update.message.reply_text(f"✅ Seller @{seller} agreed!")
    else:
        if deal[7] == 1:
            await update.message.reply_text("✅ You already agreed!")
            return
        conn.execute('UPDATE deals SET buyer_agreed=1 WHERE deal_id=?', (deal_id,))
        await update.message.reply_text(f"✅ Buyer @{buyer} agreed!")
    
    conn.commit()
    
    # Check both agreed
    deal = conn.execute('SELECT * FROM deals WHERE deal_id=?', (deal_id,)).fetchone()
    if deal[6] == 1 and deal[7] == 1:
        amount = deal[4]
        fee = calculate_fee(amount)
        total = amount + fee
        
        if not UPI_CONFIG:
            await update.message.reply_text("❌ No UPI configured! Contact owner.\nOwner use: /addupi keyword upi name")
            return
        
        keyword = random.choice(list(UPI_CONFIG.keys()))
        upi_info = UPI_CONFIG[keyword]
        qr = generate_qr(upi_info['upi'], upi_info['name'], total)
        
        conn.execute('UPDATE deals SET status=? WHERE deal_id=?', ('payment_pending', deal_id))
        conn.commit()
        
        msg = f"""
💳 PAYMENT REQUIRED

Deal ID: {deal_id}
Amount: ₹{amount:,.0f}
Fee: ₹{fee:,.0f}
Total: ₹{total:,.0f}
UPI: {upi_info['upi']}
Name: {upi_info['name']}

⚠️ Send screenshot with /paid

👨‍💻 @venom_xhere
"""
        
        await update.message.reply_photo(qr, caption=msg)
        await update.message.reply_text(f"🎉 Both parties agreed! Payment QR generated.\nDeal ID: {deal_id}")

# ========== PAID ==========
async def paid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.effective_user.username
    
    deal = conn.execute('SELECT * FROM deals WHERE buyer=? AND status="payment_pending"', (username,)).fetchone()
    if not deal:
        await update.message.reply_text("❌ No pending payment found!")
        return
    
    context.user_data['paid_deal_id'] = deal[0]
    await update.message.reply_text("📸 Send your payment screenshot")

async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not is_admin(user_id):
        await update.message.reply_text("❌ Only admins can view screenshots!")
        return
    
    deal_id = context.user_data.get('paid_deal_id')
    if not deal_id:
        return
    
    deal = conn.execute('SELECT * FROM deals WHERE deal_id=?', (deal_id,)).fetchone()
    if not deal:
        return
    
    photo = await update.message.photo[-1].get_file()
    img = await photo.download_as_bytearray()
    
    msg = f"💰 PAYMENT SCREENSHOT\n\nDeal: {deal_id}\nBuyer: @{deal[2]}\nSeller: @{deal[1]}\nAmount: ₹{deal[4]}\n\n/approve {deal_id}"
    
    for admin_id in ADMINS:
        try:
            await update.message.bot.send_photo(admin_id, img, caption=msg)
        except:
            pass
    
    await update.message.reply_text("✅ Screenshot sent to admin! Waiting for approval...")
    context.user_data.pop('paid_deal_id', None)

# ========== APPROVE ==========
async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Only admins can approve!")
        return
    
    if len(context.args) < 1:
        await update.message.reply_text("/approve DEAL_ID")
        return
    
    deal_id = context.args[0]
    deal = conn.execute('SELECT * FROM deals WHERE deal_id=?', (deal_id,)).fetchone()
    
    if not deal:
        await update.message.reply_text("❌ Deal not found!")
        return
    
    if deal[5] != 'payment_pending':
        await update.message.reply_text(f"❌ Deal status: {deal[5]}")
        return
    
    conn.execute('UPDATE deals SET status=? WHERE deal_id=?', ('payment_verified', deal_id))
    conn.commit()
    
    await update.message.bot.send_message(deal[1], f"✅ PAYMENT VERIFIED!\n\nAmount: ₹{deal[4]}\n\nDeliver product to @{deal[2]}")
    await update.message.bot.send_message(deal[2], f"✅ PAYMENT VERIFIED!\n\nAfter receiving product, type: /release {deal_id}")
    
    await update.message.reply_text(f"✅ Payment approved for {deal_id}")

# ========== REJECT ==========
async def reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Only admins can reject!")
        return
    
    if len(context.args) < 1:
        await update.message.reply_text("/reject DEAL_ID")
        return
    
    deal_id = context.args[0]
    deal = conn.execute('SELECT * FROM deals WHERE deal_id=?', (deal_id,)).fetchone()
    
    if not deal:
        await update.message.reply_text("❌ Deal not found!")
        return
    
    if deal[5] != 'payment_pending':
        await update.message.reply_text(f"❌ Deal status: {deal[5]}")
        return
    
    conn.execute('UPDATE deals SET status=? WHERE deal_id=?', ('payment_rejected', deal_id))
    conn.commit()
    
    await update.message.bot.send_message(deal[2], f"❌ PAYMENT REJECTED!\n\nYour payment was rejected.")
    await update.message.reply_text(f"❌ Payment rejected for {deal_id}")

# ========== RELEASE ==========
async def release(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.effective_user.username
    
    deal = conn.execute('SELECT * FROM deals WHERE buyer=? AND status="payment_verified"', (username,)).fetchone()
    if not deal:
        await update.message.reply_text("❌ No deal found for release!")
        return
    
    deal_id = deal[0]
    conn.execute('UPDATE deals SET status=? WHERE deal_id=?', ('waiting_upi', deal_id))
    conn.commit()
    
    await update.message.reply_text(f"✅ Release requested!\n\nSeller @{deal[1]}, send your UPI:\n/send_upi {deal_id} your@upi")

# ========== SEND UPI ==========
async def send_upi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 2:
        await update.message.reply_text("/send_upi DEAL_ID UPI_ID")
        return
    
    deal_id = context.args[0]
    upi_id = context.args[1]
    username = update.effective_user.username
    
    deal = conn.execute('SELECT * FROM deals WHERE deal_id=?', (deal_id,)).fetchone()
    if not deal:
        await update.message.reply_text("❌ Deal not found!")
        return
    
    if deal[1] != username:
        await update.message.reply_text("❌ Only seller can send UPI!")
        return
    
    if deal[5] != 'waiting_upi':
        await update.message.reply_text(f"❌ Deal status: {deal[5]}")
        return
    
    conn.execute('UPDATE deals SET status=?, release_info=? WHERE deal_id=?', ('waiting_release', upi_id, deal_id))
    conn.commit()
    
    for admin_id in ADMINS:
        await update.message.bot.send_message(admin_id, f"💰 RELEASE REQUEST\n\nDeal: {deal_id}\nSeller: @{deal[1]}\nAmount: ₹{deal[4]}\nUPI: {upi_id}\n\n/release_done {deal_id}")
    
    await update.message.reply_text(f"✅ UPI sent! Waiting for admin release.\n\nUPI: {upi_id}\nAmount: ₹{deal[4]}")

# ========== RELEASE DONE ==========
async def release_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Only admins can release!")
        return
    
    if len(context.args) < 1:
        await update.message.reply_text("/release_done DEAL_ID")
        return
    
    deal_id = context.args[0]
    deal = conn.execute('SELECT * FROM deals WHERE deal_id=?', (deal_id,)).fetchone()
    
    if not deal:
        await update.message.reply_text("❌ Deal not found!")
        return
    
    if deal[5] != 'waiting_release':
        await update.message.reply_text(f"❌ Deal status: {deal[5]}")
        return
    
    conn.execute('UPDATE deals SET status=? WHERE deal_id=?', ('completed', deal_id))
    conn.commit()
    
    await update.message.bot.send_message(deal[1], f"🎉 RELEASE DONE!\n\nAmount ₹{deal[4]} credited.\n\nThanks for dealing with VENOM ESCROW!")
    await update.message.bot.send_message(deal[2], f"🎉 DEAL COMPLETED!\n\nThanks for using VENOM ESCROW!")
    
    await update.message.reply_text(f"✅ Payment released for {deal_id}")

# ========== UNKNOWN ==========
async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return

# ========== REGISTER ==========
app.add_handler(CommandHandler('start', start))
app.add_handler(CommandHandler('addadmin', addadmin))
app.add_handler(CommandHandler('listadmins', listadmins))
app.add_handler(CommandHandler('addupi', addupi))
app.add_handler(CommandHandler('listupi', listupi))
app.add_handler(CommandHandler('paid', paid))
app.add_handler(CommandHandler('approve', approve))
app.add_handler(CommandHandler('reject', reject))
app.add_handler(CommandHandler('release', release))
app.add_handler(CommandHandler('send_upi', send_upi))
app.add_handler(CommandHandler('release_done', release_done))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
app.add_handler(MessageHandler(filters.COMMAND, unknown))

if __name__ == "__main__":
    print("🔥 VENOM ESCROW BOT STARTED!")
    app.run_polling()