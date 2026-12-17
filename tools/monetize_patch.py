#!/usr/bin/env python3
"""Патч сайта timlabs.online (26 сен 2026): подбор мастера, подписка, цели Метрики.

Идемпотентен: каждая вставка помечена меткой tl-*-v1 и не дублируется.
Запуск из корня репозитория: python3 tools/monetize_patch.py [--dry]

Юридические рамки (сверено с политикой /privacy/ и 152-ФЗ, 38-ФЗ):
- Подбор НЕ собирает данные на сайте: ответы остаются в браузере и только
  складываются в текст, который человек сам отправляет в мессенджер.
- Цели Метрики уходят, только если Метрика уже загружена (то есть человек
  нажал «Принять»); в параметрах цели — только адрес страницы, без личных данных.
- Цен нет. Рекламных вставок нет (нет вознаграждения от мастеров — не реклама).
"""
import importlib.util
import json
import os
import re
import html as html_mod
import subprocess
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = "--dry" in sys.argv
SITE = "https://timlabs.online/"
WA = "79938917761"
CHANNEL = "https://t.me/timlabs_journal"

SKIP_DIRS = {"privacy", "consent", "terms", ".git", "tools", "assets", "media"}

SVC = {
    "ekskursii-kislovodsk": "Авторские экскурсии по Кисловодску и КМВ",
    "retrit-otshelnik": "Ретрит «Отшельник» у Железноводска",
    "bratstvo-edinomyshlennikov": "Сообщество единомышленников",
    "massage-kislovodsk": "Аппаратный массаж на дому в Кисловодске",
}
# Какие услуги уместны под рубрикой (рубрика берётся из карточек журнала).
RUBRIC_SVC = {
    "Эмоции и психология": ["bratstvo-edinomyshlennikov", "retrit-otshelnik"],   # (15.10) /transformacionnyj-retrit/ снята — перенаправление; Умас — мастер, не «центр» (канон проекта)
    "Развитие": ["bratstvo-edinomyshlennikov", "retrit-otshelnik"],
    "Осознанность и ретриты": ["ekskursii-kislovodsk", "retrit-otshelnik"],
}
RETREAT_SLUGS = ("retrit", "yoga")
# Статьи, где предложение услуг неуместно совсем.
NO_SVC = {"doula-smerti"}
# Рубрики, где предложение услуг мастеров не к месту (ИИ-автоматизация — услуги Тимура).
NO_SVC_RUBRICS = {"ИИ-автоматизация"}

# ---------------------------------------------------------------- блоки
# (3 окт, локальная) короткий путь к заявке: вопрос в боте без анкеты, бот знает страницу (start=q_<адрес>)
ASK_BTN = '<a data-tlp="ask" href="https://t.me/TimLabs_bot?start=q" target="_blank" rel="noopener">Задать вопрос в Telegram</a>'
ASK_JS = r'''<!--tl-ask-v1--><script>(function(){
var slug=(location.pathname.replace(/\/$/,'').split('/').pop()||'home').replace(/[^a-z0-9-]/gi,'').slice(0,50);
var url='https://t.me/TimLabs_bot?start=q_'+slug;
var l=document.querySelectorAll('[data-tlp="ask"]');for(var i=0;i<l.length;i++)l[i].href=url;
var b=document.getElementById('tl-clip-btn');
if(b)b.addEventListener('click',function(e){e.stopImmediatePropagation();window.open(url,'_blank','noopener');
try{if(typeof ym==='function')ym(111725024,'reachGoal','ask_click',{page:location.pathname});}catch(_){}} ,true);
})();</script>'''

PODBOR = r"""<!--tl-podbor-v1--><section class="tlp" id="tl-podbor" aria-labelledby="tlp-h" data-picker="compact">
<h2 id="tlp-h">Подобрать мастера</h2>
<p class="tlp-intro">Укажите, что вам нужно, и выберите удобный способ связи.</p>
<fieldset><legend>Что важно сейчас?</legend><div class="tlp-ch">
<label><input type="radio" name="tlp-what" value="беременность и роды"><span>Беременность и роды</span></label>
<label><input type="radio" name="tlp-what" value="тело и восстановление"><span>Тело и восстановление</span></label>
<label><input type="radio" name="tlp-what" value="ретрит или поездка по КМВ"><span>Ретрит или поездка по КМВ</span></label>
<label><input type="radio" name="tlp-what" value="внутренняя опора и сообщество" aria-label="Внутренняя опора и сообщество"><span>Опора и сообщество</span></label>
<label><input type="radio" name="tlp-what" value="другое"><span>Другое</span></label>
</div></fieldset>
<div class="tlp-selects">
<label>Формат<select name="tlp-where">
<option value="">Любой формат</option><option value="на месте, Кавминводы">Кавминводы</option>
<option value="онлайн">Онлайн</option><option value="пока не знаю">Пока не знаю</option>
</select></label>
<label>Когда<select name="tlp-when">
<option value="">Без срока</option><option value="в ближайшие дни">В ближайшие дни</option>
<option value="в этом месяце">В этом месяце</option><option value="пока присматриваюсь">Присматриваюсь</option>
</select></label>
</div>
<div class="tlp-go">
<a class="tlp-main" data-tlp="wa" href="https://wa.me/__WA__" target="_blank" rel="noopener"><span>Написать в WhatsApp <span aria-hidden="true">↗</span></span></a>
<a data-tlp="tg" href="https://t.me/TimLabs_bot?start=podbor" target="_blank" rel="noopener"><span>Telegram-бот</span></a>
__ASK__
</div>
<small>Ответы не сохраняются на сайте: они только складываются в текст сообщения, и вы сами решаете, отправлять ли его. Не указывайте диагнозы и сведения о здоровье. Подробнее — в <a href="/privacy/">политике обработки данных</a>. Практики мастеров носят велнес-характер и не являются медицинской помощью.</small>
<script>(function(){
  var box=document.getElementById('tl-podbor');
  if(!box)return;
  var wa=box.querySelector('[data-tlp="wa"]'), tg=box.querySelector('[data-tlp="tg"]');
  if(!wa || !tg)return;
  function update(){
    var choices=Array.from(box.querySelectorAll('input[name="tlp-what"]'));
    var topic=choices.findIndex(function(choice){return choice.checked;})+1;
    var format=box.querySelector('[name="tlp-where"]'), timing=box.querySelector('[name="tlp-when"]');
    var text=['Здравствуйте, Тим! Хочу подобрать мастера.'];
    if(topic)text.push('Что важно: '+choices[topic-1].value+'.');
    if(format.value)text.push('Формат: '+format.value+'.');
    if(timing.value)text.push('Когда: '+timing.value+'.');
    text.push('Нашёл(ла) вас на странице: '+location.origin+location.pathname);
    wa.href='https://wa.me/__WA__?text='+encodeURIComponent(text.join('\n'));
    tg.href='https://t.me/TimLabs_bot?start=podbor'+
      (topic?'_w'+topic:'')+(format.selectedIndex?'_f'+format.selectedIndex:'')+
      (timing.selectedIndex?'_t'+timing.selectedIndex:'');
  }
  box.addEventListener('change',update);
  window.addEventListener('pageshow',update);
  update();
  box.addEventListener('click',function(event){
    var link=event.target.closest&&event.target.closest('[data-tlp]');
    if(!link)return;
    try{if(typeof ym==='function')ym(111725024,'reachGoal','podbor_send',{via:link.getAttribute('data-tlp'),page:location.pathname});}catch(_){}
  });
})();</script>
</section>""".replace("__WA__", WA).replace("__ASK__", ASK_BTN)


def upgrade_picker(html):
    """Project the current picker while retaining the home disclosure UI."""
    marker = re.compile(r'(<!--tl-podbor-v1-->\s*<section\b(?=[^>]*\bid="tl-podbor")[^>]*>).*?</section>', re.S)
    def replace(match):
        previous = match.group(0)
        if 'data-picker="compact"' in match.group(1):
            return previous
        updated = match.group(1)[:-1] + ' data-picker="compact">' + PODBOR[PODBOR.index('\n'):]
        if 'class="tl-home-picker"' not in previous:
            return updated
        title = updated.index('<h2 id="tlp-h">')
        body = updated.index('<fieldset>', title)
        end = updated.rindex('</section>')
        opened = ' open' if re.search(r'<details\b[^>]*\bopen(?:\s|>)', previous) else ''
        return (updated[:title] + '<details class="tl-home-picker"' + opened +
                '><summary>' + updated[title:body].rstrip() + '</summary>\n' +
                updated[body:end] + '</details>\n' + updated[end:])
    return marker.sub(replace, html, count=1)


SUB = """<!--tl-sub-v1--><div class="tls" style="margin:24px 0;padding:16px 18px;border:1px solid var(--stroke,rgba(255,255,255,.12));border-radius:14px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between">
<span style="flex:1 1 240px;color:var(--text,#e7ecf7)">📬 Новые статьи журнала «Компас» — в Telegram-канале</span>
<a href="%s" target="_blank" rel="noopener" style="padding:10px 16px;border-radius:10px;background:var(--cyan,#00b4ff);color:#00121f;font-weight:600;text-decoration:none">Подписаться</a>
</div>""" % CHANNEL

GOALS = r"""<!--tl-goals-v1--><script>/* цели Метрики: только после согласия (ym есть лишь после «Принять»), без личных данных */
(function(){function g(id,p){try{if(typeof ym==='function')ym(111725024,'reachGoal',id,p||{page:location.pathname});}catch(e){}}
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href]');if(!a)return;var h=a.getAttribute('href')||'';
if(/wa\.me|whatsapp\.com/.test(h))g('wa_click');
else if(/t\.me\/timlabs_journal/i.test(h))g('channel_click');
else if(/t\.me\/TimLabs_bot/i.test(h))g('bot_click');
else if(/t\.me\//.test(h))g('tg_click');
else if(/^tel:/.test(h))g('tel_click');
else if(/^mailto:/.test(h))g('mail_click');
else if(/timlabs\.online\/(massage-kislovodsk|ekskursii-kislovodsk|retrit-otshelnik|transformacionnyj-retrit|bratstvo|podgotovka|soprovozhdenie|vosstanovlenie|konsultaciya)/.test(a.href))g('service_click');
else if(a.host&&a.host!==location.host)g('outbound_master');},true);})();</script>"""


DONATE = r"""<!--tl-donate-v2--><a id="tl-donate" href="https://finance.ozon.ru/apps/sbp/ozonbankpay/01a185ec-6f36-7447-a97a-2944ba12dfc2" target="_blank" rel="noopener" title="Перевод по СБП через любой банк" aria-label="Поддержать проект: перевод по СБП через любой банк">
<span aria-hidden="true">💙</span><span class="tld-t">Поддержать проект</span><button type="button" class="tld-x" aria-label="Скрыть">×</button></a>
<style>
#tl-donate{position:fixed;left:14px;bottom:14px;z-index:900;display:flex;align-items:center;gap:8px;padding:9px 10px 9px 14px;border-radius:999px;
  font:600 .82rem/1 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#e7ecf7;text-decoration:none;
  background:rgba(12,17,32,.72);border:1px solid rgba(0,180,255,.35);box-shadow:0 8px 28px rgba(0,0,0,.4),0 0 18px rgba(0,180,255,.15);
  -webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);opacity:0;transform:translateY(12px);pointer-events:none;transition:opacity .35s,transform .35s,border-color .2s}
#tl-donate.on{opacity:1;transform:none;pointer-events:auto}
#tl-donate:hover{border-color:#d100ff}
#tl-donate:focus-visible{outline:2px solid #00b4ff;outline-offset:3px}
#tl-donate .tld-x{all:unset;cursor:pointer;width:20px;height:20px;display:grid;place-items:center;border-radius:50%;color:#9aa3b8;font-size:1rem}
#tl-donate .tld-x:hover{color:#fff;background:rgba(255,255,255,.1)}
@media (max-width:480px){#tl-donate{font-size:.78rem;padding:8px 8px 8px 12px}}
@media (prefers-reduced-motion:reduce){#tl-donate{transition:none}}
</style>
<script>(function(){var d=document.getElementById('tl-donate');if(!d)return;
function ok(){try{return !!localStorage.getItem('tl-consent-v2')&&!sessionStorage.getItem('tl-donate-off');}catch(e){return true;}}
function upd(){var h=document.documentElement,sc=(h.scrollTop||document.body.scrollTop)/Math.max(1,h.scrollHeight-innerHeight);
d.classList.toggle('on',ok()&&sc>.3&&sc<.97);}
addEventListener('scroll',upd,{passive:true});addEventListener('click',function(){setTimeout(upd,80)});
d.querySelector('.tld-x').addEventListener('click',function(e){e.preventDefault();e.stopPropagation();try{sessionStorage.setItem('tl-donate-off','1')}catch(_){};d.classList.remove('on');});
})();</script>"""


# The legacy rubric index only covers card-link, not modern pj-card pages.
# Opt in at reviewed page boundaries. Do not reclassify the whole journal,
# touch unmarked historical picker blocks, or rewrite editorial related links.
def without_picker(html):
    return ('<div class="eyebrow">ИИ-автоматизация</div>' in html and
            ('<!--tl-b2b-article-v1-->' in html or '<!--tl-podbor-v1-->' not in html))


# Reuse the one capture listener in tl-goals-v1. No additional persistence,
# no personal URL arguments, and no second bot_click for the same gesture.
B2B = r"""/* tl-b2b-v1 */
if(typeof window.tlConsentAllowed!=='function'||window.tlConsentAllowed()!==true||window.__tlMetrikaRevoked)return;
var route=a.getAttribute('data-tl-b2b');
if(route){
  var base='https://t.me/TimLabs_bot?start=ai',dest=base.slice(0,-2)+route;
  if(!/^ai_(?:(?:hub|bot|footprint|agents|sales|content|assistant|reports|journal)_(?:hero|end)|sales_article)$/.test(route))return;
  if(h!==base&&h!==dest)return;
  a.setAttribute('href',dest);
  setTimeout(function(){if(a.getAttribute('href')===dest)a.setAttribute('href',base);},0);
  if(window.__tlMetrikaInitialized)g('b2b_click',{from:location.pathname,service:route.split('_')[1],slot:route.split('_')[2]});
  return;
}
if(!window.__tlMetrikaInitialized)return;
"""


def sales_deep_link_base(h):
    """Preserve functional Telegram routing on this one landing page."""
    if 'data-tl-b2b="ai_sales_hero"' not in h:
        return h
    base = 'href="https://t.me/TimLabs_bot?start=ai_sales_service"'
    for slot in ("hero","end"):
        if h.count(base+' data-tl-b2b="ai_sales_'+slot+'"') != 1:
            raise ValueError("Unexpected sales functional links")
    old = "var base='https://t.me/TimLabs_bot?start=ai',dest=base.slice(0,-2)+route;"
    new = "var base='https://t.me/TimLabs_bot?start=ai_sales_service',dest='https://t.me/TimLabs_bot?start='+route;"
    if h.count(old) == 0 and h.count(new) == 1:
        return h
    if h.count(old) != 1 or new in h:
        raise ValueError("Unexpected sales B2B listener")
    return h.replace(old,new,1)


def b2b_goals(h):
    if 'data-tl-b2b="' not in h:
        return h
    if '/* tl-b2b-v1 */' in h:
        return sales_deep_link_base(h)
    start = h.find('<!--tl-goals-v1-->')
    end = h.find('</script>', start)
    hook = "var h=a.getAttribute('href')||'';"
    if (start < 0 or end < 0 or h.count('<!--tl-goals-v1-->') != 1
            or h[start:end].count(hook) != 1 or "'b2b_click'" in h):
        raise ValueError("Unexpected B2B goals handler")
    pos = h.index(hook, start, end) + len(hook)
    return sales_deep_link_base(h[:pos] + "\n" + B2B + h[pos:])


def rubrics():
    t = open(os.path.join(ROOT, "journal/index.html"), encoding="utf-8").read()
    return dict((s, r) for r, s in re.findall(
        r'data-rubric="([^"]*)"><a class="card-link" href="https://timlabs\.online/journal/([^"/]+)/"', t))


def fix_related(slug, rubric, html):
    m = re.search(r'(<div class="rel-list">)(.*?)(</div>)', html, re.S)
    if not m:
        return html, False
    links = re.findall(r'<a href="([^"]*)">([^<]*)</a>', m.group(2))
    svc_re = re.compile(r'^https://timlabs\.online/(%s)/$' % "|".join(
        ["massage-kislovodsk", "ekskursii-kislovodsk", "retrit-otshelnik", "transformacionnyj-retrit",
         "bratstvo-edinomyshlennikov", "podgotovka-k-rodam", "podgotovka-k-beremennosti",
         "soprovozhdenie-beremennosti-onlayn", "vosstanovlenie-posle-rodov", "konsultaciya-grudnoe-vskarmlivanie"]))
    had_svc = any(svc_re.match(h) for h, _ in links)
    keep = [(h, a) for h, a in links if not svc_re.match(h)]
    if slug in NO_SVC:
        svc = []
    elif rubric in RUBRIC_SVC:
        svc = ["retrit-otshelnik"] if (
            rubric == "Осознанность и ретриты" and any(k in slug for k in RETREAT_SLUGS)) else RUBRIC_SVC[rubric]
        svc = [(SITE + s + "/", SVC[s]) for s in svc] if had_svc else []
    else:  # рубрики, где услуги уже по смыслу: только убрать дубли
        svc = [(h, a) for h, a in links if svc_re.match(h)]
    out, seen = [], set()
    for h, a in keep[:1] + svc + keep[1:]:
        if h in seen:
            continue
        seen.add(h)
        out.append('<a href="%s">%s</a>' % (h, a))
    new = m.group(1) + "".join(out) + m.group(3)
    if new == m.group(0):
        return html, False
    return html[:m.start()] + new + html[m.end():], True


AI_TEXT = [
    ("напишите нам. Подберём формат под вашу ситуацию и покажем, что реально работает.",
     "напишите мне. Подберу формат под вашу ситуацию и покажу, что работает на практике."),
    ("Обсудить автоматизацию с Тимуром", "Обсудить автоматизацию"),
]


def ai_article_fix(slug, rub, html):
    """Статьи рубрики «ИИ-автоматизация»: ссылки «Читайте также» — на соседние статьи рубрики и услуги,
    а не на главную и политику; тексты призыва — от первого лица Тима. Идемпотентно."""
    for a, b in AI_TEXT:
        html = html.replace(a, b)
    m = re.search(r'(<div class="rel-list">)(.*?)(</div>)', html, re.S)
    if not m:
        return html
    t = open(os.path.join(ROOT, "journal/index.html"), encoding="utf-8").read()
    same = [(s_, ti) for r_, s_, ti in re.findall(
        r'data-rubric="([^"]*)"><a class="card-link" href="https://timlabs\.online/journal/([^"/]+)/"><h2 class="card-title">([^<]*)</h2>', t)
        if r_ == rub.get(slug) and s_ != slug][:3]
    links = ['<a href="%sjournal/%s/">%s</a>' % (SITE, s_, ti) for s_, ti in same]
    links += ['<a href="%sii-avtomatizaciya/#zhurnal-pod-klyuch">Журнал под ключ: статьи по поисковому спросу</a>' % SITE,
              '<a href="%sii-avtomatizaciya/#biznesu">ИИ для бизнеса: боты и агенты</a>' % SITE,
              '<a href="%sjournal/">Журнал «Компас»</a>' % SITE]
    new = m.group(1) + "".join(links) + m.group(3)
    return html if new == m.group(0) else html[:m.start()] + new + html[m.end():]


CALLOUT_VOICE = [  # (27 сен) контакт в призывах — лично Тим: первое лицо единственного числа
    ("Напишите нам", "Напишите мне"), ("напишите нам", "напишите мне"),
    ("Подберём", "Подберу"), ("подберём", "подберу"), ("поможем", "помогу"), ("Поможем", "Помогу"),
    ("Мы подскажем", "Я подскажу"), ("мы подскажем", "я подскажу"), ("подскажем", "подскажу"),
    ("ответим", "отвечу"), ("покажем", "покажу"), ("расскажем", "расскажу"),
]


TLP_GO = ('\n<a class="tlp-main" data-tlp="wa" href="https://wa.me/79938917761" target="_blank" rel="noopener">Отправить в WhatsApp</a>\n'
          '<a data-tlp="tg" href="https://t.me/TimLabs_bot?start=podbor" target="_blank" rel="noopener">Подобрать в Telegram-боте</a>\n'
          + ASK_BTN + '\n')

ARTIST = "https://music.yandex.ru/artist/25208278"

FIT = {
    "stihi/index.html": ".hero{grid-template-columns:minmax(0,1fr)}.hero>*{min-width:0;overflow-wrap:anywhere}.chip{white-space:normal;max-width:100%}",
    "music/index.html": ".path{overflow-x:clip}.rels{max-width:100%}.chip{white-space:normal;max-width:100%;text-align:center}",
    "shkola/index.html": ".week{overflow-x:clip}",
}

FOOTNOTE_META = '<p><sup>*</sup> Instagram принадлежит компании Meta Platforms Inc., признанной в Российской Федерации экстремистской организацией; её деятельность на территории РФ запрещена.</p>'

SITE_VOICE = [  # (06.10, облачная) точные фразы «мы» от лица Тима и цена вне страницы услуг
    ("Задам пару вопросов и подберём — нажмите на меня.", "Задам пару вопросов и подберу мастера — нажмите на меня."),
    ("Поможем подобрать — ТимЛабс</a>", "Помогу подобрать — Тим</a>"),
    ("Поможем подобрать формат консультации под ваш запрос.", "Помогу подобрать формат консультации под ваш запрос."),
    ("Бесплатно подберём формат под ваш запрос.", "Бесплатно подберу формат под ваш запрос."),
    ("Напишите нам — подберём мастера TimLabs.", "Напишите мне — подберу мастера TimLabs."),
    ("Напишите нам — подберём, с чего начать именно вам.", "Напишите мне — подберу, с чего начать именно вам."),
    ("Напишите нам, и мы подскажем, что подойдёт именно вам.", "Напишите мне, и я подскажу, что подойдёт именно вам."),
    ("подберём практики и маршруты под ваш темп. Напишите нам — и мы поможем составить план поездки.",
     "подберу практики и маршруты под ваш темп. Напишите мне — и я помогу составить план поездки."),
    ("Напишите ТимЛабс в Telegram — подскажем, какой формат подойдёт, и поможем связаться с мастерами.",
     "Напишите мне в Telegram — подскажу, какой формат подойдёт, и помогу связаться с мастерами."),
    ("чтобы маршрут помогли продумать, напишите нам.", "чтобы маршрут помогли продумать, напишите мне."),
    ("Бесплатный разбор рутины и план автоматизации — от 15000 ₽. Итог после бесплатного разбора.",
     "Бесплатный разбор рутины и план автоматизации. Стоимость называю после разбора."),
]


META_FIX = {  # (06.10) описания ≤160 и заголовок ≤60 для страниц витрины (генератор локальной пишет длиннее)
    "knigi/index.html": [("Книги Тимура Гуцева (Tim Rockets): 5 книг на ЛитРес и новые в работе. Аннотации, аудиообзоры и ссылки: «Путь Тима Рокетса», «Промт-инженеринг для новичков», «Мемуары зерокодера», «Исповедь артиста».",
                          "Книги Тимура Гуцева (Tim Rockets): «Путь Тима Рокетса», «Промт-инженеринг для новичков», «Мемуары зерокодера». Аннотации, аудиообзоры, ЛитРес.")],
    "music/index.html": [("Tim Rockets — музыкальный проект Тимура Гуцева на стыке хип-хопа, spoken word и электроники. 13 релизов, 22 трека с фрагментами для прослушивания и «Исповедь артиста» — история пути по главам.",
                          "Tim Rockets — музыка Тимура Гуцева: хип-хоп, spoken word и электроника. Релизы с фрагментами для прослушивания и «Исповедь артиста» по главам.")],
    "shkola/index.html": [("TimLabs School — курс по промт-инженерии: 27 уроков за 4 недели, от анатомии запроса до внедрения ИИ в работу. Программа по дням, практика с обратной связью, книга для самообучения.",
                           "Курс промт-инженерии TimLabs School: 27 уроков за 4 недели — от анатомии запроса до внедрения ИИ в работу. Программа по дням и практика.")],
    "stihi/index.html": [("Стихи Тима Рокетса — читать и слушать в авторском озвучивании | TimLabs",
                          "Стихи Тима Рокетса — читать и слушать | TimLabs")],
    "index.html": [('<img src="avatar.jpg" alt="Тим — основатель TimLabs" onerror',
                    '<img src="avatar.jpg" width="320" height="320" alt="Тим — основатель TimLabs" onerror')],
    "massage-kislovodsk/index.html": [('<a href="/partners/marafdy/posts/">Все статьи MARAFDY</a>', '<a href="/partners/marafdy/">Все статьи MARAFDY</a>')],
}


def sitemap_canonical_fix():
    """(06.10) в sitemap только канонические адреса: страница с canonical на другой адрес — убрать."""
    n = 0
    for name in ("sitemap.xml", "sitemap-images.xml"):
        sm = os.path.join(ROOT, name)
        if not os.path.exists(sm):
            continue
        s = open(sm, encoding="utf-8").read()
        o = s
        for loc in re.findall(r"<loc>(%s[^<]*/)</loc>" % re.escape(SITE), s):
            f = os.path.join(ROOT, loc[len(SITE):].lstrip("/"), "index.html")
            if not os.path.exists(f):
                continue
            c = re.search(r'<link rel="canonical" href="([^"]+)"', open(f, encoding="utf-8").read())
            if c and c.group(1) != loc:
                s = re.sub(r"\s*<url>(?:(?!</url>).)*?<loc>%s</loc>.*?</url>" % re.escape(loc), "", s, count=1, flags=re.S)
        if s != o:
            n += 1
            if not DRY:
                open(sm, "w", encoding="utf-8").write(s)
    return n


def h1_of(slug):
    f = os.path.join(ROOT, "journal", slug, "index.html")
    if not os.path.exists(f):
        return ""
    h = open(f, encoding="utf-8").read()
    if 'http-equiv="refresh"' in h:
        return ""
    m = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
    return html_mod.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""


def card_titles_sync():
    """(14.10) заголовок статьи — один: карточки журнала, JSON-LD списка и RSS берут H1 страницы.
    Движок пересобирает journal/index.html из knowledge/journal_index.json, где лежит первый заголовок статьи,
    и после переписывания возвращал старое название (Тим 14.10: «на сайте всё по-прежнему»)."""
    n = 0
    cache = {}

    def h1(slug):
        if slug not in cache:
            cache[slug] = h1_of(slug)
        return cache[slug]

    def esc(t):
        return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    jp = os.path.join(ROOT, "journal", "index.html")
    if os.path.exists(jp):
        s = open(jp, encoding="utf-8").read()
        o = s

        def card(m):
            t = h1(m.group(2))
            return m.group(1) + esc(t) + m.group(3) if t else m.group(0)

        s = re.sub(r'(<a class="card-link" href="%s/journal/([^/"]+)/"><h2 class="card-title">)[^<]*(</h2>)' % re.escape(SITE.rstrip('/')), card, s)

        s = re.sub(r'("name": ")[^"]*(", "url": "%s/journal/)([^/"]+)(/")' % re.escape(SITE.rstrip('/')),
                   lambda m: (m.group(1) + json.dumps(h1(m.group(3)), ensure_ascii=False)[1:-1] + m.group(2) + m.group(3) + m.group(4)) if h1(m.group(3)) else m.group(0), s)
        if s != o:
            n += 1
            if not DRY:
                open(jp, "w", encoding="utf-8").write(s)
    rp = os.path.join(ROOT, "rss.xml")
    if os.path.exists(rp):
        s = open(rp, encoding="utf-8").read()
        o = s

        def item(m):
            t = h1(m.group(3))
            return m.group(1) + esc(t) + m.group(2) if t else m.group(0)

        s = re.sub(r"(<item>\s*<title>)[^<]*(</title>\s*<link>%s/journal/([^/<]+)/</link>)" % re.escape(SITE.rstrip('/')), item, s)
        if s != o:
            n += 1
            if not DRY:
                open(rp, "w", encoding="utf-8").write(s)
    return n


def headline_gate():
    """(14.10, слово Тима «запрети так делать вообще») Заголовок-штамп «N полезных/простых привычек/правил/способов…»
    у статьи журнала — статья закрывается от поиска (noindex, метка <!--tl-gate-v1-->) и пишется в data/gate_log.json,
    пока заголовок не исправят; прошла проверку — метка снимается. Логика проверки — tools/topic_gate.py (та же, что для движка)."""
    try:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import topic_gate
    except Exception as e:  # pragma: no cover
        print("headline_gate: topic_gate недоступен:", e)
        return 0
    n, log = 0, []
    jd = os.path.join(ROOT, "journal")
    for slug in sorted(os.listdir(jd)) if os.path.isdir(jd) else []:
        f = os.path.join(jd, slug, "index.html")
        if not os.path.isfile(f):
            continue
        h = open(f, encoding="utf-8").read()
        if 'http-equiv="refresh"' in h:
            continue
        m = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        h1 = html_mod.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""
        ok, why = topic_gate.headline_ok(h1)
        tag = '<meta name="robots" content="noindex,follow"><!--tl-gate-v1-->\n'
        o = h
        if not ok and tag not in h:
            h = h.replace("</head>", tag + "</head>", 1)
            log.append({"slug": slug, "h1": h1, "why": why})
        if ok and tag in h:
            h = h.replace(tag, "", 1)
        if h != o:
            n += 1
            if not DRY:
                open(f, "w", encoding="utf-8").write(h)
    if log:
        print("headline_gate: ЗАКРЫТО ОТ ПОИСКА (заголовок-штамп):", "; ".join("%s — %s" % (x["slug"], x["why"]) for x in log))
        if not DRY:
            lp = os.path.join(ROOT, "data", "gate_log.json")
            try:
                old = json.load(open(lp, encoding="utf-8"))
            except Exception:
                old = []
            import datetime
            for x in log:
                x["at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            json.dump(old + log, open(lp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


LEAD_VOICE = [  # (19.10, облачная) лид и описание статьи — от первого лица Тима, не «мы» (правило 09.10)
    ("Разбираем", "Разберу"), ("Рассказываем", "Расскажу"), ("Разберём", "Разберу"), ("Расскажем", "Расскажу"),
    ("Объясняем", "Объясню"), ("Объясним", "Объясню"), ("Показываем", "Покажу"), ("Покажем", "Покажу"),
    ("Подсказываем", "Подскажу"), ("Подскажем", "Подскажу"), ("Разбираемся", "Разбираюсь"), ("Разберёмся", "Разберу"),
]


def _lead_voice(text):
    text = text.replace("— и даём простые шаги", "— и дам простые шаги").replace("от мягких, и составим план", "от мягких, и составлю план")
    for a, b in LEAD_VOICE:
        text = re.sub(r"(?<![а-яёА-ЯЁ])" + a + r"(?![а-яё])", b, text)
    return text


def lead_voice_fix():
    """Лид, meta/og/twitter-описания, JSON-LD description статей журнала, описания карточек и RSS — без «мы»."""
    n = 0
    targets = [os.path.join(ROOT, "journal", d, "index.html") for d in os.listdir(os.path.join(ROOT, "journal"))]
    targets += [os.path.join(ROOT, "journal", "index.html"), os.path.join(ROOT, "rss.xml")]
    pats = [r'(<p class="lead">)(.*?)(</p>)', r'(<meta name="description" content=")([^"]*)(")',
            r'(<meta property="og:description" content=")([^"]*)(")', r'(<meta name="twitter:description" content=")([^"]*)(")',
            r'("description": ")((?:[^"\\]|\\.)*)(")', r'(<description><!\[CDATA\[)(.*?)(\]\]></description>)', r'(<content:encoded><!\[CDATA\[)(.*?)(\]\]></content:encoded>)',
            r'(<p class="card-desc">)(.*?)(</p>)']
    for f in targets:
        if not os.path.isfile(f):
            continue
        h = open(f, encoding="utf-8").read()
        if 'http-equiv="refresh"' in h:
            continue
        o = h
        for pat in pats:
            h = re.sub(pat, lambda m: m.group(1) + _lead_voice(m.group(2)) + m.group(3), h, flags=re.S)
        if h != o:
            n += 1
            if not DRY:
                open(f, "w", encoding="utf-8").write(h)
    return n


def article_voice_fix(html):
    """Призывы статей — от лица Тима; «Читайте также» без ссылок на главную и юр. документы. Идемпотентно."""
    def cal(m):
        x = m.group(0)
        for a, b in CALLOUT_VOICE:
            x = re.sub(r"(?<![а-яёА-ЯЁ])" + re.escape(a) + r"(?![а-яё])", b, x)
        return x
    html = re.sub(r'<div class="callout">.*?</div></div>', cal, html, flags=re.S)
    m = re.search(r'(<div class="rel-list">)(.*?)(</div>)', html, re.S)
    if m:
        inner = re.sub(r'<a href="https://timlabs\.online/(?:(?:privacy|consent|terms)/)?">[^<]*</a>', "", m.group(2))
        if "timlabs.online/journal/\"" not in inner and 'timlabs.online/journal/"' not in inner:
            inner = '<a href="%sjournal/">Журнал «Компас»</a>' % SITE + inner
        if inner != m.group(2):
            html = html[:m.start()] + m.group(1) + inner + m.group(3) + html[m.end():]
    return html


def insert_before_body(html, block):
    i = html.rfind("</body>")
    return html if i < 0 else html[:i] + block + "\n" + html[i:]


def private_author_identity(private_root):
    """Load author identity only from this script's own private Git checkout."""
    root = Path(private_root)
    site = Path(ROOT)
    if (not root.is_absolute() or root == Path("/seo_agents") or root.resolve() != root
            or site != root / "site" or site.resolve() != site
            or not (site / ".git").is_dir() or (site / ".git").is_symlink()):
        raise RuntimeError("private journal root does not bind this site Git checkout")
    # Git hooks can inherit repository overrides from a different worktree.
    env = {key: value for key, value in os.environ.items()
           if key not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR"}}
    result = subprocess.run(["git", "-C", str(site), "rev-parse", "--show-toplevel"],
                            env=env, capture_output=True, text=True, timeout=15)
    if result.returncode or Path(result.stdout.strip()) != site:
        raise RuntimeError("private journal root does not bind this site Git checkout")

    path = root / "tools" / "author_identity.py"
    if not path.is_file() or path.resolve() != path:
        raise RuntimeError("private author_identity.py is missing or outside the checkout")
    spec = importlib.util.spec_from_file_location("author_identity", path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    return module


def main():
    private_root = os.environ.get("TL_PRIVATE_JOURNAL_ROOT")
    identity = private_author_identity(private_root) if private_root is not None else None
    rub = rubrics()
    stats = {"consent": 0, "related": 0, "podbor": 0, "sub": 0, "goals": 0, "utm": 0, "files": 0}
    for dp, dns, fns in os.walk(ROOT):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        if "index.html" not in fns:
            continue
        p = os.path.join(dp, "index.html")
        rel = os.path.relpath(p, ROOT)
        h = open(p, encoding="utf-8").read()
        if re.search(r"<title>(Материал перенесён|Страница удалена)", h) or 'http-equiv="refresh"' in h:
            continue  # склеенные дубли — только редирект, без блоков
        o = h
        # (05.10) испорченный код Метрики (insertBefore(k,r)} вместо (k,a)}) ) — ломал скрипт страницы
        if "a.parentNode.insertBefore(k,r)}\n" in h:
            h = h.replace("a.parentNode.insertBefore(k,r)}\n", "a.parentNode.insertBefore(k,a)})\n")
            stats["consent"] += 1
        # 1. согласие не сохранялось (ключом было само значение)
        if "localStorage.setItem(v,v)" in h:
            h = h.replace("localStorage.setItem(v,v)", "localStorage.setItem(KEY,v)")
            stats["consent"] += 1
        # (28 сен) og:description, если генератор его потерял — копия meta description
        if 'property="og:description"' not in h and 'property="og:title"' in h:
            md = re.search(r'<meta name="description" content="([^"]*)"', h)
            if md:
                i = h.find('<meta property="og:title"'); j = h.find(">", i) + 1
                h = h[:j] + '\n<meta property="og:description" content="%s">' % md.group(1) + h[j:]
        for a, b in SITE_VOICE:
            if a in h:
                h = h.replace(a, b)
                stats["voice"] = stats.get("voice", 0) + 1
        is_article = rel.startswith("journal/") and rel != "journal/index.html"
        if is_article:
            slug = rel.split("/")[1]
            h2 = article_voice_fix(h)
            if h2 != h:
                h = h2
                stats["voice"] = stats.get("voice", 0) + 1
            # (09.10) обложка статьи: media/covers/<slug>.webp|jpg|png → картинка под шапкой и og:image
            cov = next((f"media/covers/{slug}.{e}" for e in ("webp", "jpg", "png") if os.path.exists(os.path.join(ROOT, "media/covers", f"{slug}.{e}"))), None)
            if cov and "<!--tl-cover-v1-->" not in h and '<figure class="cover">' not in h and "</header>" in h:   # (27.10) новый шаблон ставит обложку сам — иначе две обложки
                t1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
                alt = html_mod.escape(re.sub(r"<[^>]+>", "", t1.group(1)).strip()) if t1 else ""
                fig = ('\n  <!--tl-cover-v1--><figure class="tl-cover" style="margin:18px 0 8px"><img src="/%s" alt="%s" width="1200" height="630" '
                       'style="width:100%%;height:auto;border-radius:16px;display:block" fetchpriority="high"></figure>' % (cov, alt))
                i = h.find("</header>") + len("</header>")
                h = h[:i] + fig + h[i:]
                h = re.sub(r'(<meta property="og:image" content=")[^"]*', lambda m: m.group(1) + SITE + cov, h, count=1)
                stats["cover"] = stats.get("cover", 0) + 1
            # (09.10, слово Тима «пиши всегда от моего лица») автор статей — Тим, не «редакция»
            for a, c in (('<span class="author">Редакция ТимЛабс</span>', '<span class="author">Тимур Гуцев</span>'),
                         ('<span class="author">Редакция TimLabs</span>', '<span class="author">Тимур Гуцев</span>'),
                         ('"author": {"@type": "Organization", "name": "Редакция TimLabs"}',
                          '"author": {"@type": "Person", "name": "Тимур Гуцев", "url": "https://timlabs.online/"}')):
                if a in h:
                    h = h.replace(a, c)
                    stats["author"] = stats.get("author", 0) + 1
            # (31.10) Link only an already-confirmed Tim byline; release requires a published profile.
            if identity is None:
                if "/seo_agents/tools" not in sys.path:
                    sys.path.insert(0, "/seo_agents/tools")
                import author_identity
                identity = author_identity
            h2 = identity.apply_if_ready(h, rel)
            if h2 != h:
                h = h2
                stats["author_identity"] = stats.get("author_identity", 0) + 1
            h, ch = fix_related(slug, rub.get(slug, ""), h)
            stats["related"] += ch
            if "<!--tl-sub-v1-->" not in h:
                anchor = h.find('<p class="disclaimer">')
                if anchor > 0:
                    h = h[:anchor] + SUB + "\n  " + h[anchor:]
                    stats["sub"] += 1
            # (27 сен, облачная) статьи рубрики ИИ: «Читайте также» по теме и текст от первого лица Тима
            if rub.get(slug) in NO_SVC_RUBRICS:
                h2 = ai_article_fix(slug, rub, h)
                if h2 != h:
                    h = h2
                    stats["related"] += 1
            # (27 сен, локальная) рубрика «ИИ-автоматизация» — не про мастеров: подбор не ставим, уже вставленный снимаем
            if rub.get(slug) in NO_SVC_RUBRICS or without_picker(h):
                h2 = re.sub(r'<!--tl-podbor-v1--><section class="tlp" id="tl-podbor".*?</section>\s*', "", h, flags=re.S)
                if h2 != h:
                    h = h2
                    stats["podbor"] += 1
            elif "<!--tl-podbor-v1-->" not in h and slug not in NO_SVC:
                anchor = h.find('<section class="related">')
                if anchor < 0:
                    anchor = h.find('<p class="disclaimer">')
                if anchor > 0:
                    h = h[:anchor] + PODBOR + "\n\n  " + h[anchor:]
                    stats["podbor"] += 1
        if rel == "index.html":
            if "<!--tl-podbor-v1-->" not in h:
                a = h.find('<div class="cta-row">', h.find('id="p-care"'))
                if a > 0:
                    h = h[:a] + PODBOR + "\n      " + h[a:]
                    stats["podbor"] += 1
            if 'href="#tl-podbor"' not in h:
                h = h.replace('<div class="hero-cta">',
                              '<div class="hero-cta">\n      <a class="btn" href="#tl-podbor">Подобрать мастера за минуту</a>', 1)
            for site in ("https://ramagor.ru", "https://marafdi.clients.site/"):
                new = site + ("&" if "?" in site else "?") + "utm_source=timlabs&utm_medium=referral&utm_campaign=home"
                if 'href="%s"' % site in h:
                    h = h.replace('href="%s"' % site, 'href="%s"' % new)
                    stats["utm"] += 1
        # (06.10) движок заменял кнопки подбора обычными контактами — скрипт блока падал (wa = null)
        m = re.search(r'(<section class="tlp" id="tl-podbor".*?<div class="tlp-go">)(.*?)(</div>)', h, re.S)
        if m and 'data-tlp="wa"' not in m.group(2):
            h = h[:m.start(2)] + TLP_GO + h[m.end(2):]
            stats["podbor"] += 1
        for a, b in META_FIX.get(rel, []):
            if a in h:
                h = h.replace(a, b)
                stats["meta"] = stats.get("meta", 0) + 1
        # (06.10) awemusicmedia.ru не открывается даже с телефона (слово Тима) — общая ссылка артиста
        # band.link/imBUw — профиль с QR-кодом вместо площадок (Тим, 06.10) — тоже на Яндекс Музыку
        if "awemusicmedia.ru/" in h or "band.link/imBUw" in h:
            h = re.sub(r"https?://awemusicmedia\.ru/[A-Za-z0-9_-]+|https://band\.link/imBUw", ARTIST, h)
            stats["deadlink"] = stats.get("deadlink", 0) + 1
        # (06.10) витрина шире экрана телефона: длинный чип, лента синглов, сдвиг карточек дня до появления
        if rel in FIT and "<!--tl-fit-v1-->" not in h and "</head>" in h:
            h = h.replace("</head>", "<!--tl-fit-v1--><style>" + FIT[rel] + "</style>\n</head>", 1)
            stats["fit"] = stats.get("fit", 0) + 1
        # (11.10) обложки на карточках журнала без alt — подставить заголовок карточки
        if rel == "journal/index.html" and 'class="card-cover" src="/media/covers/' in h:
            def _card(m):
                c = m.group(0)
                if 'class="card-cover" src="/media/covers/' not in c or 'alt=""' not in c:
                    return c
                t = re.search(r'<h2 class="card-title">(.*?)</h2>', c, re.S)
                return c.replace('alt=""', 'alt="' + html_mod.escape(re.sub(r"<[^>]+>", "", t.group(1)).strip()) + '"', 1) if t else c
            h2 = re.sub(r'<article class="card[^"]*".*?</article>', _card, h, flags=re.S)
            if h2 != h:
                h = h2; stats["alt"] = stats.get("alt", 0) + 1
        # (11.10, слово Тима «чтобы не нарваться на штрафы») чужие сервисы без реферальных меток, цен и кнопок-призывов
        if "t.me/BrainAid_bot?start=ref" in h:
            h = re.sub(r'<a class="btn" href="https://t\.me/BrainAid_bot[^"]*"[^>]*>[^<]*</a>\s*', "", h)
            h = h.replace("https://t.me/BrainAid_bot?start=ref6983437462", "https://t.me/BrainAid_bot")
            h = re.sub(r"<p>По тарифам на день публикации.*?смотрите в боте\.</p>", "", h, flags=re.S)
            stats["adlaw"] = stats.get("adlaw", 0) + 1
        # (11.10) упоминание Instagram в тексте — со звёздочкой и сноской про Meta (закон о запрете)
        if re.search(r"Instagram(?!<sup>|\*|[^<]*</a>)", h) and "Meta Platforms" not in h:
            h = re.sub(r"Instagram(?!<sup>|\*)", "Instagram<sup>*</sup>", h, count=1)
            h = h.replace("</footer>", "  " + FOOTNOTE_META + "\n  </footer>", 1)
            stats["meta"] = stats.get("meta", 0) + 1
        # (06.10) карточка для соцсетей, если её нет
        if 'name="twitter:card"' not in h and 'property="og:image"' in h:
            head = re.search(r"<head\b[^>]*>.*?</head\s*>", h, re.I | re.S)
            if head and 'property="og:image"' in head.group():
                image = re.search(r'<meta\s+property="og:image"[^>]*>', head.group(), re.I)
                j = head.start() + (image.end() if image else head.group().rfind("<"))
                h = h[:j] + '\n<meta name="twitter:card" content="summary_large_image">' + h[j:]
                stats["tw"] = stats.get("tw", 0) + 1
        # (3 окт) кнопка «Задать вопрос» в блоках подбора; скрипт подставляет адрес страницы и ведёт скрепку туда же
        if "<!--tl-podbor-v1-->" in h and 'data-tlp="ask"' not in h:
            tgb = '<a data-tlp="tg" href="https://t.me/TimLabs_bot?start=podbor" target="_blank" rel="noopener">Подобрать в Telegram-боте</a>'
            if tgb in h:
                h = h.replace(tgb, tgb + "\n" + ASK_BTN, 1)
                stats["ask"] = stats.get("ask", 0) + 1
        if "<!--tl-ask-v1-->" not in h and ("tl-clip-btn" in h or 'data-tlp="ask"' in h):
            h = insert_before_body(h, ASK_JS)
            stats["askjs"] = stats.get("askjs", 0) + 1
        if "<!--tl-donate-v1-->" in h:          # (29.10, слово Тима) донат: Дзен → перевод по СБП (Ozon Банк); старая плашка заменяется целиком
            h = re.sub(r"<!--tl-donate-v1-->.*?</script>", lambda m: DONATE, h, count=1, flags=re.S)
            stats["donate_v2"] = stats.get("donate_v2", 0) + 1
        if "<!--tl-donate-v2-->" not in h:
            h = insert_before_body(h, DONATE)
            stats["donate"] = stats.get("donate", 0) + 1
        if "<!--tl-goals-v1-->" not in h:
            h = insert_before_body(h, GOALS)
            stats["goals"] += h != o
        h = b2b_goals(h)
        if h != o:
            stats["files"] += 1
            if not DRY:
                open(p, "w", encoding="utf-8").write(h)
    stats["sitemap"] = sitemap_canonical_fix()
    stats["titles"] = card_titles_sync()
    stats["gate"] = headline_gate()
    stats["lead_voice"] = lead_voice_fix()
    print(stats)


if __name__ == "__main__":
    main()
