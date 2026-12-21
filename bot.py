import os
import discord
from discord.ext import commands
from datetime import datetime, timezone
from keep_alive import keep_alive
from auto_restart import start_auto_restart

start_auto_restart(12)  # 12 saatte bir restart atar

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.moderation = True

bot = commands.Bot(command_prefix="!", intents=intents)
LOG_KANAL_ID = 1581845873695137872


async def setup_hook():
    await bot.load_extension("ai_chat")
    await bot.load_extension("music")
    await bot.tree.sync()


bot.setup_hook = setup_hook

# İşlem Türleri Sözlüğü
ISLEMLER = {
    "guild_update": "Sunucu Ayarları Güncellendi",
    "channel_create": "Kanal Oluşturuldu",
    "channel_update": "Kanal Güncellendi",
    "channel_delete": "Kanal Silindi",
    "overwrite_create": "Kanal İzinleri Oluşturuldu",
    "overwrite_update": "Kanal İzinleri Güncellendi",
    "overwrite_delete": "Kanal İzinleri Silindi",
    "kick": "Üye Sunucudan Atıldı (Kick)",
    "member_prune": "Üyeler Temizlendi (Prune)",
    "ban": "Üye Yasaklandı (Ban)",
    "unban": "Üye Yasağı Kaldırıldı (Unban)",
    "member_update": "Üye Bilgileri Güncellendi",
    "member_role_update": "Üye Rolleri Güncellendi",
    "member_move": "Üye Ses Kanalına Taşındı",
    "member_disconnect": "Üyenin Ses Bağlantısı Kesildi",
    "bot_add": "Sunucuya Bot Eklendi",
    "role_create": "Rol Oluşturuldu",
    "role_update": "Rol Güncellendi",
    "role_delete": "Rol Silindi",
    "invite_create": "Davet Bağlantısı Oluşturuldu",
    "invite_update": "Davet Bağlantısı Güncellendi",
    "invite_delete": "Davet Bağlantısı Silindi",
    "webhook_create": "Webhook Oluşturuldu",
    "webhook_update": "Webhook Güncellendi",
    "webhook_delete": "Webhook Silindi",
    "emoji_create": "Emoji Eklendi",
    "emoji_update": "Emoji Güncellendi",
    "emoji_delete": "Emoji Silindi",
    "message_delete": "Mesaj Silindi",
    "message_bulk_delete": "Toplu Mesaj Silindi",
    "message_pin": "Mesaj Sabitlendi",
    "message_unpin": "Mesaj Sabitlemesi Kaldırıldı",
    "sticker_create": "Çıkartma (Sticker) Eklendi",
    "sticker_update": "Çıkartma (Sticker) Güncellendi",
    "sticker_delete": "Çıkartma (Sticker) Silindi",
    "thread_create": "Alt Başlık Oluşturuldu",
    "thread_update": "Alt Başlık Güncellendi",
    "thread_delete": "Alt Başlık Silindi",
    "automod_rule_create": "Oto-Moderasyon Kuralı Oluşturuldu",
    "automod_rule_update": "Oto-Moderasyon Kuralı Güncellendi",
    "automod_rule_delete": "Oto-Moderasyon Kuralı Silindi",
    "automod_block_message": "Oto-Moderasyon Mesaj Engelledi",
    "automod_flag_to_channel": "Oto-Moderasyon Mesajı Bildirdi",
    "automod_user_communication_disabled": "Oto-Moderasyon Zaman Aşımı Uyguladı",
    "soundboard_sound_create": "Ses Paneli Sesi Eklendi",
    "soundboard_sound_update": "Ses Paneli Sesi Güncellendi",
    "soundboard_sound_delete": "Ses Paneli Sesi Silindi"
}

# Özellik İsimleri Sözlüğü
OZELLIKLER = {
    "id": "Hedef ID",
    "type": "Hedef Türü",
    "name": "İsim",
    "topic": "Kanal Konusu",
    "bitrate": "Bit Hızı",
    "user_limit": "Kullanıcı Limiti",
    "rate_limit_per_user": "Yavaş Mod (Saniye)",
    "position": "Sıralama",
    "roles": "Roller",
    "nick": "Takma Ad",
    "mute": "Sunucuda Susturma",
    "deaf": "Sunucuda Sağırlaştırma",
    "communication_disabled_until": "Zaman Aşımı Bitiş Süresi",
    "code": "Davet Kodu",
    "channel": "Kanal",
    "inviter": "Oluşturan",
    "uses": "Kullanım Sayısı",
    "max_uses": "Maksimum Kullanım",
    "max_age": "Geçerlilik Süresi (Saniye)",
    "temporary": "Geçici Üyelik",
    "color": "Renk",
    "hoist": "Ayrı Göster",
    "mentionable": "Etiketlenebilir",
    "permissions": "Genel İzinler",
    "allow": "Verilen İzinler",
    "deny": "Yasaklanan İzinler",
    "nsfw": "Yaş Sınırı (NSFW)",
    "archived": "Arşivlendi",
    "locked": "Kilitlendi",
    "auto_archive_duration": "Otomatik Arşivleme Süresi"
}

# İzin İsimleri Sözlüğü
IZIN_ADLARI = {
    "administrator": "Yönetici",
    "view_audit_log": "Denetim Kaydını Görüntüle",
    "manage_guild": "Sunucuyu Yönet",
    "manage_roles": "Rolleri Yönet",
    "manage_channels": "Kanalları Yönet",
    "kick_members": "Üyeleri At",
    "ban_members": "Üyeleri Yasakla",
    "create_instant_invite": "Davet Oluştur",
    "change_nickname": "Kullanıcı Adı Değiştir",
    "manage_nicknames": "Kullanıcı Adlarını Yönet",
    "manage_emojis_and_stickers": "Emoji ve Çıkartmaları Yönet",
    "manage_webhooks": "Webhook'ları Yönet",
    "view_channel": "Kanalı Görüntüle",
    "send_messages": "Mesaj Gönder",
    "send_tts_messages": "Metin Okuma Mesajı Gönder",
    "manage_messages": "Mesajları Yönet",
    "embed_links": "Bağlantı Yerleştir",
    "attach_files": "Dosya Ekle",
    "read_message_history": "Mesaj Geçmişini Oku",
    "mention_everyone": "@everyone Kullan",
    "use_external_emojis": "Harici Emoji Kullan",
    "add_reactions": "Tepki Ekle",
    "connect": "Ses Kanalına Bağlan",
    "speak": "Konuş",
    "stream": "Video / Yayın Aç",
    "mute_members": "Üyeleri Sustur",
    "deafen_members": "Üyeleri Sağırlaştır",
    "move_members": "Üyeleri Taşı",
    "use_vad": "Ses Eylemi Kullan",
    "priority_speaker": "Öncelikli Konuşmacı",
    "moderate_members": "Üyelere Zaman Aşımı Uygula",
    "send_messages_in_threads": "Alt Başlıklarda Mesaj Gönder",
    "create_public_threads": "Herkese Açık Alt Başlık Oluştur",
    "create_private_threads": "Özel Alt Başlık Oluştur",
    "manage_threads": "Alt Başlıkları Yönet",
    "use_external_stickers": "Harici Çıkartma Kullan",
    "use_application_commands": "Uygulama Komutlarını Kullan"
}

DEGER_SOZLUGU = {
    "private": "Özel (Üye)",
    "role": "Rol",
    "member": "Üye",
    "text": "Metin Kanalı",
    "voice": "Ses Kanalı",
    "category": "Kategori"
}

KULLANICI_ISLEMLERI = {
    "kick",
    "ban",
    "unban",
    "member_update",
    "member_role_update",
    "member_move",
    "member_disconnect",
    "bot_add"
}


def izinleri_coz(eski_perm, yeni_perm):
    eski_set = {k for k, v in eski_perm if v} if isinstance(eski_perm, discord.Permissions) else set()
    yeni_set = {k for k, v in yeni_perm if v} if isinstance(yeni_perm, discord.Permissions) else set()

    eklenenler = [IZIN_ADLARI.get(i, i) for i in (yeni_set - eski_set)]
    cikarilanlar = [IZIN_ADLARI.get(i, i) for i in (eski_set - yeni_set)]

    sonuc = []
    if eklenenler:
        sonuc.append(f"✅ Eklenen: {', '.join(eklenenler)}")
    if cikarilanlar:
        sonuc.append(f"❌ Kaldırılan: {', '.join(cikarilanlar)}")
    return " | ".join(sonuc) if sonuc else None


def deger_cevir(deger):
    if deger is None:
        return "Yok"
    if isinstance(deger, bool):
        return "Evet" if deger else "Hayır"
    if hasattr(deger, "mention"):
        return deger.mention
    metin = str(deger)
    if metin in DEGER_SOZLUGU:
        return DEGER_SOZLUGU[metin]
    if metin.startswith("<") and metin.endswith(">"):
        return None
    return metin


@bot.event
async def on_ready():
    print(f"{bot.user} aktif ve Türkçe log tutuyor!")


@bot.event
async def on_audit_log_entry_create(entry: discord.AuditLogEntry):
    log_kanali = bot.get_channel(LOG_KANAL_ID)
    if not log_kanali:
        try:
            log_kanali = await bot.fetch_channel(LOG_KANAL_ID)
        except Exception:
            return

    ham_islem = entry.action.name
    yapan = entry.user.mention if entry.user else "Bilinmiyor"

    if not entry.target:
        hedef = "Yok"
    elif hasattr(entry.target, "mention"):
        hedef = entry.target.mention
    elif isinstance(entry.target, discord.Object) and ham_islem in KULLANICI_ISLEMLERI:
        hedef = f"<@{entry.target.id}>"
    else:
        hedef = str(entry.target)

    islem_turu = ISLEMLER.get(ham_islem, ham_islem.replace("_", " ").upper())
    sebep = entry.reason if entry.reason else "Belirtilmemiş"

    embed = discord.Embed(
        title=f"📋 {islem_turu}",
        color=discord.Color.orange(),
        timestamp=datetime.now(timezone.utc)
    )
    embed.add_field(name="👤 İşlemi Yapan", value=yapan, inline=True)
    embed.add_field(name="🎯 Hedef", value=hedef, inline=True)
    embed.add_field(name="📝 Sebep", value=sebep, inline=False)

    if entry.before and entry.after:
        degisiklikler = []
        for attr, eski_deger in entry.before:
            yeni_deger = getattr(entry.after, attr, None)
            if eski_deger != yeni_deger:
                ozellik_adi = OZELLIKLER.get(attr, attr)

                # İzin bitlerini (Permissions) tek tek Türkçe isimlerine çevir
                if isinstance(eski_deger, discord.Permissions) or isinstance(yeni_deger, discord.Permissions):
                    izin_farki = izinleri_coz(eski_deger, yeni_deger)
                    if izin_farki:
                        degisiklikler.append(f"**{ozellik_adi}:** {izin_farki}")
                    continue

                eski_tr = deger_cevir(eski_deger)
                yeni_tr = deger_cevir(yeni_deger)

                if eski_tr is None or yeni_tr is None or attr == "flags":
                    continue

                # Etiket (mention) ise backtick içine alma ki @kullanıcı düzgün görünsün
                eski_gosterim = eski_tr if eski_tr.startswith("<") else f"`{eski_tr}`"
                yeni_gosterim = yeni_tr if yeni_tr.startswith("<") else f"`{yeni_tr}`"
                degisiklikler.append(f"**{ozellik_adi}:** {eski_gosterim} ➔ {yeni_gosterim}")

        if degisiklikler:
            embed.add_field(
                name="🔄 Değişiklikler",
                value="\n".join(degisiklikler[:10]),
                inline=False
            )

    await log_kanali.send(embed=embed)


keep_alive()
bot.run(os.environ.get("TOKEN"))
