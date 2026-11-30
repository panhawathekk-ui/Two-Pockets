"""Currency metadata used for display and rounding."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Currency:
    """A currency as the site shows it.

    Attributes:
        code: ISO 4217 three-letter code, e.g. ``"KHR"``.
        name: Human-readable name, e.g. ``"Cambodian riel"``.
        symbol: Short symbol, e.g. ``"៛"``. May be empty.
        decimals: How many decimal places to show for an amount.
    """

    code: str
    name: str
    symbol: str = ""
    decimals: int = 2


# Currencies whose everyday amounts have no decimal places. The riel has
# an official minor unit, but nothing smaller than 100 riel circulates.
ZERO_DECIMAL = frozenset(
    {"KHR", "JPY", "KRW", "VND", "LAK", "IDR", "CLP", "ISK", "PYG", "UGX",
     "XAF", "XOF", "MMK"}
)

# (name, symbol) for the currencies people in Cambodia use most.
_KNOWN = {
    "USD": ("US dollar", "$"),
    "KHR": ("Cambodian riel", "៛"),
    "THB": ("Thai baht", "฿"),
    "VND": ("Vietnamese dong", "₫"),
    "LAK": ("Lao kip", "₭"),
    "CNY": ("Chinese yuan", "¥"),
    "EUR": ("Euro", "€"),
    "JPY": ("Japanese yen", "¥"),
    "KRW": ("South Korean won", "₩"),
    "SGD": ("Singapore dollar", "S$"),
    "MYR": ("Malaysian ringgit", "RM"),
    "IDR": ("Indonesian rupiah", "Rp"),
    "PHP": ("Philippine peso", "₱"),
    "MMK": ("Myanmar kyat", "K"),
    "HKD": ("Hong Kong dollar", "HK$"),
    "TWD": ("New Taiwan dollar", "NT$"),
    "INR": ("Indian rupee", "₹"),
    "GBP": ("British pound", "£"),
    "AUD": ("Australian dollar", "A$"),
    "NZD": ("New Zealand dollar", "NZ$"),
    "CAD": ("Canadian dollar", "C$"),
    "CHF": ("Swiss franc", "Fr"),
    "SEK": ("Swedish krona", "kr"),
    "NOK": ("Norwegian krone", "kr"),
    "DKK": ("Danish krone", "kr"),
    "RUB": ("Russian ruble", "₽"),
    "AED": ("UAE dirham", "د.إ"),
    "SAR": ("Saudi riyal", "﷼"),
    "QAR": ("Qatari riyal", "﷼"),
    "TRY": ("Turkish lira", "₺"),
    "ZAR": ("South African rand", "R"),
    "BRL": ("Brazilian real", "R$"),
    "MXN": ("Mexican peso", "$"),
    "BDT": ("Bangladeshi taka", "৳"),
    "PKR": ("Pakistani rupee", "₨"),
    "LKR": ("Sri Lankan rupee", "Rs"),
    "NPR": ("Nepalese rupee", "Rs"),
    "MOP": ("Macanese pataca", "MOP$"),
    "BND": ("Brunei dollar", "B$"),
    "ILS": ("Israeli new shekel", "₪"),
    "PLN": ("Polish zloty", "zł"),
    "CZK": ("Czech koruna", "Kč"),
    "HUF": ("Hungarian forint", "Ft"),
    "XAU": ("Gold, troy ounce", "oz"),
}

# Precious metals the site accepts alongside currencies.
METALS = frozenset({"XAU"})

# Shown first in drop-downs and on the rate board, in this order.
FEATURED = (
    "USD", "KHR", "THB", "VND", "CNY", "EUR", "JPY", "KRW", "SGD",
    "MYR", "LAK", "GBP", "AUD", "HKD", "TWD", "INR", "PHP", "CAD",
    "XAU",
)

# Active ISO 4217 codes. Used to drop crypto tokens and metals from feeds
# that mix them in with real currencies.
ISO_4217 = frozenset("""
AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB
BRL BSD BTN BWP BYN BZD CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP
DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF
IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK
LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN
NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF
SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SYP SZL THB TJS TMT TND TOP
TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND VUV WST XAF XCD XOF XPF YER ZAR
ZMW ZWL
""".split())


def get_currency(code: str) -> Currency:
    """Return display metadata for ``code``.

    Unknown but valid codes still work; they are shown by their code.
    """
    code = code.upper()
    name, symbol = _KNOWN.get(code, (code, ""))
    if code in METALS:
        decimals = 4
    else:
        decimals = 0 if code in ZERO_DECIMAL else 2
    return Currency(code=code, name=name, symbol=symbol, decimals=decimals)


def sort_codes(codes):
    """Sort currency codes: featured ones first, then alphabetically."""
    order = {code: i for i, code in enumerate(FEATURED)}
    return sorted(codes, key=lambda c: (order.get(c, len(order)), c))
