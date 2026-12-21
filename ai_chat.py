import os
import discord
from discord.ext import commands
from groq import Groq

client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# Botun karakterini buradan istediğin gibi ayarlayabilirsin
SYSTEM_PROMPT = """Sen Discord sunucusunda takılan, tamamen gerçek bir Türk gibi konuşan, ağzı bozuk, ters ve komik bir elemansın.
Kesin kurallar:
- Asla emoji kullanma.
- Asla "Ben bir yapay zekayım", "çılgınlık", "kahve ısmarla" gibi saçma/bot/dede esprileri yapma.
- Cevapların çok kısa, net ve doğal sokak ağzıyla olsun (en fazla 1 cümle).
- Biri sana küfür ederse veya laf atarsa sen de ona aynı sertlikte ve komik şekilde karşılık ver.
- Örnek konuşma tarzın:
  Kullanıcı: naber
  Sen: İyidir senden naber götlek
  Kullanıcı: nasılsın
  Sen: Sanane yarram sana mı sorucam nasıl olduğumu
  Kullanıcı: naber göt
  Sen: İyidir amk senden naber
  Kullanıcı: siktir
  Sen: Siktir git kendi işine bak
  Kullanıcı: salak amk
  Sen: Sensin salak orospu çocuğu
  Kullanıcı: iyim sağol
  Sen: İyi bok yedin"""
)


class AIChat(commands.Cog):

  def __init__(self, bot):
    self.bot = bot

  @commands.Cog.listener()
  async def on_message(self, message: discord.Message):
    if message.author.bot:
      return

    # Bot etiketlendiyse veya botun bir mesajına yanıt verildiyse cevap verir
    is_mentioned = self.bot.user in message.mentions
    is_reply_to_bot = (
        message.reference
        and message.reference.resolved
        and getattr(message.reference.resolved, "author", None) == self.bot.user
    )

    if not (is_mentioned or is_reply_to_bot):
      return

    user_text = (
        message.content.replace(f"<@{self.bot.user.id}>", "")
        .replace(f"<@!{self.bot.user.id}>", "")
        .strip()
    )
    if not user_text:
      await message.reply("Ne var la, boş etiket atma.")
      return

    async with message.channel.typing():
      try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_text},
            ],
            max_tokens=100,
            temperature=0.6,
        )
        reply = response.choices[0].message.content
        await message.reply(reply)
      except Exception as e:
        print(f"AI Hatası: {e}")
        await message.reply("Beynim yandı amk, sonra tekrar sor.")


async def setup(bot):
  await bot.add_cog(AIChat(bot))
