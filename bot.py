import os
import discord
from discord.ext import commands
from datetime import datetime
from keep_alive import keep_alive

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.moderation = True

bot = commands.Bot(command_prefix="!", intents=intents)
LOG_KANAL_ID = 1581845873695137872

@bot.event
async def on_ready():
    print(f"{bot.user} aktif!")

@bot.event
async def on_audit_log_entry_create(entry: discord.AuditLogEntry):
    log_kanali = bot.get_channel(LOG_KANAL_ID)
    if not log_kanali:
        return

    yapan = f"{entry.user} (`{entry.user.id}`)" if entry.user else "Bilinmiyor"
    hedef = f"{entry.target} (`{getattr(entry.target, 'id', 'Yok')}`)" if entry.target else "Yok"
    islem_turu = entry.action.name.replace("_", " ").upper()
    sebep = entry.reason if entry.reason else "Belirtilmemiş"

    embed = discord.Embed(
        title=f"📋 Denetim Kaydı: {islem_turu}",
        color=discord.Color.orange(),
        timestamp=datetime.utcnow()
    )
    embed.add_field(name="👤 İşlemi Yapan", value=yapan, inline=True)
    embed.add_field(name="🎯 Hedef", value=hedef, inline=True)
    embed.add_field(name="📝 Sebep", value=sebep, inline=False)

    if entry.before and entry.after:
        degisiklikler = []
        for attr, eski_deger in entry.before:
            yeni_deger = getattr(entry.after, attr, None)
            if eski_deger != yeni_deger:
                degisiklikler.append(f"**{attr}:** `{eski_deger}` ➔ `{yeni_deger}`")
        if degisiklikler:
            embed.add_field(name="🔄 Değişiklikler", value="\n".join(degisiklikler[:10]), inline=False)

    await log_kanali.send(embed=embed)

keep_alive()
bot.run(os.environ.get("TOKEN"))