import random
import os
import tempfile

# ====== Налаштування TTS ======
USE_TTS = True
TTS_LANG = "uk"

def say(text: str):
    if not USE_TTS or not text:
        return
    try:
        from gtts import gTTS
        from playsound import playsound

        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as fp:
            path = fp.name
        gTTS(text=text, lang=TTS_LANG).save(path)
        try:
            playsound(path)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
    except Exception:
        pass

# ====== Утиліти ======
def clamp(x, lo=0, hi=100):
    return max(lo, min(hi, x))

# ====== Каталог звичайного магазину ======
SHOP_ITEMS = {
    "🍫 Смаколик": (8,   {"hunger": -15, "fun": +5},          "Трошки ситості і гарний настрій"),
    "🥤 Вода":     (5,   {"thirst": -25},                      "Гасить спрагу"),
    "🧼 Мило":     (12,  {"cleanliness": +35},                 "Стаєш охайнішим"),
    "⚡ Енергетик":(15,  {"energy": +25, "thirst": +10},       "Бадьорість, але захочеться пити"),
    "🎲 Іграшка":  (20,  {"fun": +30, "energy": -5},           "Розвага піднімає настрій"),
    "💉 Медпак":   (30,  {"hp": +25, "energy": -5, "thirst": +5}, "Лікує, але трохи виснажує"),
}

# ====== Кімнатні предмети (пасивні бонуси) ======
# name: (ціна, опис, модифікатори)
# Модифікатори:
#   tick_mult: множники до пасивних змін за хід ( <1 = менше зростає/спадає )
#   play_fun_mult: множник до приросту fun під час гри
#   work_pay_mult: множник до зарплати
#   injury_mult:   множник до шкоди від травм (<1 = менше шкодить)
#   work_extra:    додаткові дельти під час роботи (наприклад спрага +5)
#   comfort:       очки комфорту (сумуються і дають +настрій щоходу)
ROOM_ITEMS = {
    "🛏️ Ліжко": (
        60, "Зменшує втому від часу.",
        {"tick_mult": {"sleep": 0.7}, "comfort": 2}
    ),
    "🧊 Холодильник": (
        55, "Повільніше зростає голод.",
        {"tick_mult": {"hunger": 0.75}, "comfort": 1}
    ),
    "🚰 Кулер": (
        50, "Повільніше зростає спрага.",
        {"tick_mult": {"thirst": 0.75}, "comfort": 1}
    ),
    "🧹 Робот-пилосос": (
        70, "Повільніше падає охайність.",
        {"tick_mult": {"cleanliness": 0.7}, "comfort": 2}
    ),
    "🪴 Рослина": (
        35, "Повільніше падає настрій.",
        {"tick_mult": {"fun": 0.7}, "comfort": 2}
    ),
    "🕹️ Ігрова приставка": (
        80, "Більше радості від гри.",
        {"play_fun_mult": 1.25, "comfort": 3}
    ),
    "🩹 Домашня аптечка": (
        65, "Менше шкоди від травм.",
        {"injury_mult": 0.7, "comfort": 1}
    ),
    "☕ Кавомашина": (
        75, "Вища зарплата, але сильніше хочеться пити після роботи.",
        {"work_pay_mult": 1.2, "work_extra": {"thirst": +5}, "comfort": 2}
    ),
}

# ====== Економіка ======
RENT_PERIOD = 7         # кожні 7 ходів
RENT_COST   = 25
UTIL_PERIOD = 5         # кожні 5 ходів
UTIL_BASE   = 10        # базова сума
UTIL_PER_ITEM = 2       # за кожен кімнатний предмет додається до рахунку


class Tom:
    def __init__(self):
        self.hp           = 100
        self.energy       = 100
        self.fun          = 100
        self.hunger       = 0
        self.sleep        = 100
        self.toilet       = 0
        self.thirst       = 0
        self.cleanliness  = 100
        self.turn         = 1

        # економіка та інвентар/кімната
        self.money        = 20
        self.inventory    = {}
        self.room         = set()

        # лічильники економіки
        self._since_rent  = 0
        self._since_util  = 0

    # ------------ перевірка життя ------------
    def is_alive(self):
        if self.hp <= 0:
            msg = "Гру завершено: у Тома закінчились життя."
            print("❌", msg); say(msg); return False
        if self.energy <= 0:
            msg = "Том знепритомнів від виснаження."
            print("⚡", msg); say(msg); return False
        if self.hunger >= 100:
            msg = "Том помер від голоду."
            print("🍗❌", msg); say(msg); return False
        if self.thirst >= 100:
            msg = "Том помер від спраги."
            print("🥤❌", msg); say(msg); return False
        if self.sleep <= 0:
            msg = "Том звалився від недосипу."
            print("😴❌", msg); say(msg); return False
        if self.fun <= 0:
            msg = "Том засумував і втік від тебе."
            print("😿", msg); say(msg); return False
        if self.cleanliness <= 0:
            msg = "Том занадто брудний і захворів."
            print("🧼❌", msg); say(msg); return False
        if self.toilet >= 100:
            msg = "Том більше не зміг терпіти…"
            print("🚽💥", msg); say(msg); return False
        return True

    def show(self):
        comfort = self.total_comfort() if hasattr(self, "total_comfort") else 0
        money = getattr(self, "money", 0)
        since_r = getattr(self, "_since_rent", 0)
        since_u = getattr(self, "_since_util", 0)

        header = f"\n— Хід #{self.turn} —  💰 Гроші: {money}"
        if comfort:
            header += f"   🏠 Комфорт: {comfort}"
        if since_r or since_u:
            try:
                from __main__ import RENT_PERIOD, UTIL_PERIOD
                header += (f"\n🏚️ До оренди: {max(0, RENT_PERIOD - since_r)} ход(ів), "
                           f"до комуналки: {max(0, UTIL_PERIOD - since_u)} ход(ів)")
            except Exception:
                pass

        lines = [
            self._fmt_stat("❤️ Життя", "hp", self.hp),
            self._fmt_stat("⚡ Енергія", "energy", self.energy),
            self._fmt_stat("😺 Настрій", "fun", self.fun),
            self._fmt_stat("💤 Сон", "sleep", self.sleep),
            self._fmt_stat("🧼 Охайність", "cleanliness", self.cleanliness),

            # інвертовані для виводу (100 = краще)
            self._fmt_stat("🍗 Ситість", "hunger", self.hunger),
            self._fmt_stat("💧 Зволоження", "thirst", self.thirst),
            self._fmt_stat("🚽 Комфорт", "toilet", self.toilet),
        ]

        print(header)
        print("\n".join(lines))

    # ===== Кімнатні модифікатори =====
    def has_room_item(self, name: str) -> bool:
        return name in self.room

    def total_comfort(self) -> int:
        total = 0
        for name in self.room:
            _, _, cfg = ROOM_ITEMS[name]
            total += int(cfg.get("comfort", 0))
        return total

    def room_mods(self):
        mods = {
            "tick_mult": {},
            "play_fun_mult": 1.0,
            "work_pay_mult": 1.0,
            "injury_mult": 1.0,
            "work_extra": {},
            "comfort": self.total_comfort(),
        }
        for name in self.room:
            _, _, cfg = ROOM_ITEMS[name]
            if "tick_mult" in cfg:
                for stat, m in cfg["tick_mult"].items():
                    mods["tick_mult"][stat] = mods["tick_mult"].get(stat, 1.0) * m
            if "play_fun_mult" in cfg:
                mods["play_fun_mult"] *= cfg["play_fun_mult"]
            if "work_pay_mult" in cfg:
                mods["work_pay_mult"] *= cfg["work_pay_mult"]
            if "injury_mult" in cfg:
                mods["injury_mult"] *= cfg["injury_mult"]
            if "work_extra" in cfg:
                for k, v in cfg["work_extra"].items():
                    mods["work_extra"][k] = mods["work_extra"].get(k, 0) + v
        return mods

    # ===== Базові хелпери =====
    def apply(self, **delta):
        for name, change in delta.items():
            curr = getattr(self, name)
            setattr(self, name, clamp(curr + change))

    # ------------ дії ------------
    def eat(self):
        self.apply(
            hunger = -random.randint(15, 30),
            energy = +random.randint(5, 10),
            thirst = +random.randint(5, 10),
            toilet = +random.randint(10, 20),
            cleanliness = -random.randint(0, 5),
        )
        print("🍽️ Том поїв."); say("Том поїв.")
        return self.after_action()

    def drink(self):
        self.apply(
            thirst = -random.randint(20, 35),
            energy = +random.randint(2, 8),
            toilet = +random.randint(10, 20),
        )
        print("🥤 Том попив води."); say("Том попив води.")
        return self.after_action()

    def sleep_action(self):
        self.apply(
            sleep  = +random.randint(25, 40),
            energy = +random.randint(15, 30),
            hunger = +random.randint(5, 15),
            thirst = +random.randint(5, 15),
            cleanliness = -random.randint(0, 5),
        )
        print("🛌 Том поспав."); say("Том поспав.")
        return self.after_action()

    def play(self):
        mods = self.room_mods()
        fun_gain = random.randint(15, 25)
        fun_gain = int(round(fun_gain * mods["play_fun_mult"]))
        self.apply(
            fun         = +fun_gain,
            energy      = -random.randint(10, 20),
            hunger      = +random.randint(5, 10),
            thirst      = +random.randint(5, 10),
            cleanliness = -random.randint(5, 15),
        )
        print("🎮 Том пограв."); say("Том пограв.")
        return self.after_action()

    def wash(self):
        self.apply(
            cleanliness = +random.randint(30, 50),
            energy      = -random.randint(2, 5),
        )
        print("🧼 Том помився."); say("Том помився.")
        return self.after_action()

    def toilet_action(self):
        self.apply(
            toilet = -random.randint(30, 60),
            cleanliness = +random.randint(0, 10),
        )
        print("🚽 Том сходив у туалет."); say("Том сходив у туалет.")
        return self.after_action()

    def heal(self):
        # 10% бракована аптечка
        if random.random() < 0.10:
            self.apply(hp=-random.randint(5, 15), fun=-random.randint(5, 10))
            print("💊❌ Бракована аптечка! Томові гірше…")
            say("Бракована аптечка. Томові гірше.")
        else:
            self.apply(hp=+random.randint(10, 20), energy=-random.randint(5, 10),
                       thirst=+random.randint(5, 10), toilet=+random.randint(0, 10))
            print("💊 Том скористався аптечкою і почувся краще.")
            say("Том скористався аптечкою і почувся краще.")
        return self.after_action()

    def work(self):
        mods = self.room_mods()
        # базова зарплата
        base_pay = random.randint(12, 25)
        pay = base_pay
        # шанс премії 25%
        if random.random() < 0.25:
            bonus = random.randint(8, 20)
            pay += bonus
            print(f"🎁 Премія: +{bonus} монет!"); say("Премія!")
        # множник зарплати від кімнатних предметів
        pay = int(round(pay * mods["work_pay_mult"]))
        # шанс травми 12% (зменшується шкода, якщо є відповідний предмет)
        if random.random() < 0.12:
            dmg = random.randint(8, 18)
            dmg = int(round(dmg * mods["injury_mult"]))
            self.apply(hp=-dmg, cleanliness=-random.randint(5, 12), fun=-random.randint(3, 8))
            print(f"🩹 Невелика травма на роботі: -{dmg} HP."); say("Том травмувався на роботі.")
        # витрати ресурсів від роботи
        self.apply(energy=-random.randint(10, 20), hunger=+random.randint(8, 14),
                   thirst=+random.randint(8, 14), toilet=+random.randint(4, 10))
        # додаткові дельти від предметів (наприклад: кавомашина додає спраги)
        for k, v in mods["work_extra"].items():
            self.apply(**{k: v})
        self.money += pay
        print(f"💼 Том попрацював і заробив {pay} монет."); say("Том попрацював і заробив гроші.")
        return self.after_action()

    # ------------ пасивні ефекти та події ------------
    def tick(self):
        delta = {
            "hunger":      +random.randint(3, 8),
            "thirst":      +random.randint(4, 9),
            "energy":      -random.randint(2, 6),
            "sleep":       -random.randint(2, 6),
            "cleanliness": -random.randint(1, 4),
            "fun":         -random.randint(0, 4),
            "toilet":      +random.randint(2, 6),
        }
        mods = self.room_mods()
        for stat, mult in mods["tick_mult"].items():
            if stat in delta:
                delta[stat] = int(round(delta[stat] * mult))
        self.apply(**delta)

        # Комфорт дає пасивний підйом настрою (+1..+3 за хід)
        comfort_bonus = min(3, max(0, mods["comfort"] // 2))
        if comfort_bonus:
            self.apply(fun=+comfort_bonus)

        if self.hunger > 80 or self.thirst > 80 or self.cleanliness < 20:
            self.apply(hp = -random.randint(5, 10))
        else:
            self.apply(hp = +random.randint(0, 2))

    def random_event(self):
        if random.random() > 0.30:
            return
        events = [
            ("Знайшов смаколик",               {"hunger": -15, "fun": +5},   "Том знайшов смаколик."),
            ("Розбив кружку — стрес",          {"fun": -10, "cleanliness": -5}, "Том розбив кружку і засмутився."),
            ("Погладили — приємно",            {"fun": +12},                 "Тома погладили. Йому приємно."),
            ("Переїв — важко рухатись",        {"hunger": -10, "energy": -8}, "Том переїв і тепер важко рухатись."),
            ("Перепив — терміново в туалет",   {"thirst": -10, "toilet": +20}, "Том перепив. Потрібен туалет."),
            ("Потрапив під дощ",               {"cleanliness": -20, "energy": -5}, "Том змок під дощем."),
        ]
        msg, delta, voice = random.choice(events)
        self.apply(**delta)
        print(f"🔔 Подія: {msg}")
        say(voice)

    # ===== Економіка за розкладом =====
    def economy_tick(self):
        # Рух лічильників
        self._since_rent += 1
        self._since_util += 1

        # Оренда
        if self._since_rent >= RENT_PERIOD:
            self._since_rent = 0
            self.money -= RENT_COST
            print(f"🏚️ Сплачено оренду: -{RENT_COST} монет.")
            say("Сплачено оренду.")
            if self.money < 0:
                print("⚠️ Борги тиснуть на Тома. Настрій падає.")
                self.apply(fun=-5)

        # Комунальні
        if self._since_util >= UTIL_PERIOD:
            self._since_util = 0
            bill = UTIL_BASE + UTIL_PER_ITEM * len(self.room)
            self.money -= bill
            print(f"💡 Рахунок за комунальні: -{bill} монет.")
            say("Сплачено комунальні послуги.")
            if self.money < 0:
                print("⚠️ Борги за комуналку. Том нервує.")
                self.apply(fun=-3)

    def after_action(self):
        self.tick()
        self.random_event()
        self.economy_tick()
        self.turn += 1
        self.show()
        return self.is_alive()

    # ====== Інвентар ======
    def add_item(self, name: str, qty=1):
        self.inventory[name] = self.inventory.get(name, 0) + qty

    def use_item(self, name: str):
        if self.inventory.get(name, 0) <= 0:
            print("❗ Такого предмета немає."); say("Немає такого предмета.")
            return True
        price, effects, _ = SHOP_ITEMS.get(name, (0, {}, ""))
        for k, v in effects.items():
            self.apply(**{k: v})
        self.inventory[name] -= 1
        if self.inventory[name] <= 0:
            del self.inventory[name]
        print(f"✅ Використано: {name}")
        say(f"Використано {name}.")
        self.show()
        return self.is_alive()

    def _view_value(self, name: str, value: int) -> int:
        """Повертає значення для відображення (100 = краще для всіх)."""
        invert = {"hunger", "thirst", "toilet"}
        return 100 - value if name in invert else value

    def _fmt_stat(self, label: str, name: str, value: int) -> str:
        """Форматує один рядок показника (без примітки про 100)."""
        v = self._view_value(name, value)
        return f"{label}: {v:3d}"


# ====== Меню магазину та інвентарю ======
def shop_menu(tom: Tom):
    print("\n🛒 Магазин (у тебе", tom.money, "монет):")
    for i, (name, (price, _, desc)) in enumerate(SHOP_ITEMS.items(), start=1):
        print(f" {i}. {name} — {price} монет  ·  {desc}")
    print(" 0. Назад")

    choice = input("> Обери товар: ").strip()
    if choice == "0":
        return True
    try:
        idx = int(choice) - 1
        if idx < 0 or idx >= len(SHOP_ITEMS):
            raise ValueError
        item_name = list(SHOP_ITEMS.keys())[idx]
    except ValueError:
        print("Невірний вибір.")
        return True

    try:
        qty = int(input("Скільки купити? ").strip() or "1")
        if qty <= 0:
            print("Кількість має бути > 0.")
            return True
    except ValueError:
        print("Невірна кількість.")
        return True

    price = SHOP_ITEMS[item_name][0] * qty
    if tom.money < price:
        print("💸 Не вистачає грошей."); say("Не вистачає грошей.")
        return True

    tom.money -= price
    tom.add_item(item_name, qty)
    print(f"✅ Куплено: {item_name} ×{qty} за {price} монет.")
    say("Покупка виконана.")
    return tom.after_action()

def inventory_menu(tom: Tom):
    if not tom.inventory:
        print("\n🎒 Інвентар порожній."); say("Інвентар порожній.")
        return True
    print("\n🎒 Інвентар:")
    items = list(tom.inventory.items())
    for i, (name, qty) in enumerate(items, start=1):
        print(f" {i}. {name} ×{qty}")
    print(" 0. Назад")

    choice = input("> Що використати? ").strip()
    if choice == "0":
        return True
    try:
        idx = int(choice) - 1
        if idx < 0 or idx >= len(items):
            raise ValueError
        name = items[idx][0]
    except ValueError:
        print("Невірний вибір.")
        return True

    return tom.use_item(name)

def room_shop_menu(tom: Tom):
    print("\n🏠 Кімната — предмети з пасивними бонусами (у тебе", tom.money, "монет):")
    for i, (name, (price, desc, _)) in enumerate(ROOM_ITEMS.items(), start=1):
        owned = " ✅" if tom.has_room_item(name) else ""
        print(f" {i}. {name} — {price} монет  ·  {desc}{owned}")
    print(" 0. Назад")

    choice = input("> Обери предмет: ").strip()
    if choice == "0":
        return True

    try:
        idx = int(choice) - 1
        if idx < 0 or idx >= len(ROOM_ITEMS):
            raise ValueError
        item_name = list(ROOM_ITEMS.keys())[idx]
    except ValueError:
        print("Невірний вибір.")
        return True

    if tom.has_room_item(item_name):
        print("У тебе вже є цей предмет.")
        return True

    price = ROOM_ITEMS[item_name][0]
    if tom.money < price:
        print("💸 Не вистачає грошей."); say("Не вистачає грошей.")
        return True

    tom.money -= price
    tom.room.add(item_name)
    print(f"✅ Придбано до кімнати: {item_name} за {price} монет.")
    say("Покупка для кімнати виконана.")
    return tom.after_action()

# ====== Основний цикл ======
def main():
    tom = Tom()
    tom.show()
    say("Вітаю! Обери дію для Тома.")

    actions = {
        "1": ("🍽️ Їсти", tom.eat),
        "2": ("🥤 Пити", tom.drink),
        "3": ("🛌 Спати", tom.sleep_action),
        "4": ("🎮 Грати", tom.play),
        "5": ("🧼 Купатися", tom.wash),
        "6": ("🚽 Туалет", tom.toilet_action),
        "7": ("💊 Аптечка", tom.heal),
        "8": ("💼 Працювати", tom.work),
        "9": ("🛒 Магазин", None),
        "10":("🎒 Інвентар", None),
        "11":("🏠 Кімната (предмети)", None),
        "0": ("🚪 Вихід", None),
    }

    while tom.is_alive():
        print("\nОбери дію:")
        for k, (title, _) in actions.items():
            print(f" {k}. {title}")
        choice = input("> ").strip()

        if choice == "0":
            print("Бувай! 👋"); say("Бувай.")
            break

        if choice == "9":
            if not shop_menu(tom): break
            else: continue

        if choice == "10":
            if not inventory_menu(tom): break
            else: continue

        if choice == "11":
            if not room_shop_menu(tom): break
            else: continue

        action = actions.get(choice)
        if not action:
            print("Невідомий вибір."); say("Невідомий вибір.")
            continue

        if action[1] and not action[1]():
            break

if __name__ == "__main__":
    main()
