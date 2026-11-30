"""Two Pockets: a dollar and riel currency converter for Phnom Penh.

The package is split into small modules so each one can be tested alone:

- ``currencies``   metadata (names, symbols, decimal places)
- ``money``        parsing and formatting of user-entered amounts
- ``providers``    where exchange rates come from (live APIs, built-in backup)
- ``storage``      SQLite database for saved rates and conversion history
- ``rate_service`` picks the best available rates, with fallbacks
- ``converter``    exact Decimal currency conversion
- ``change``       mixed dollar and riel change, the way Cambodian shops give it
"""

__version__ = "1.0.0"
