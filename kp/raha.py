"""Rahasummat käsitellään kokonaislukuina sentteinä, jotta pyöristysvirheitä ei synny."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def sentteina(arvo):
    """Muuntaa summan sentiksi. Hyväksyy int (sentit), Decimal, float ja tekstin
    kuten '1 234,56', '1234.56' tai '-12,5'. Tyhjä tai None on 0."""
    if arvo is None or arvo == '':
        return 0
    if isinstance(arvo, bool):
        raise ValueError('totuusarvo ei ole summa')
    if isinstance(arvo, int):
        return arvo
    if isinstance(arvo, float):
        arvo = repr(arvo)
    if isinstance(arvo, str):
        t = arvo.strip().replace(' ', '').replace(' ', '').replace('€', '')
        if ',' in t and '.' in t:
            t = t.replace('.', '')
        t = t.replace(',', '.')
        arvo = t
    try:
        d = Decimal(arvo)
    except InvalidOperation:
        raise ValueError('ei summa: %r' % (arvo,))
    senttia = (d * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    if senttia != d * 100:
        raise ValueError('summassa on enemmän kuin kaksi desimaalia: %s' % arvo)
    return int(senttia)


def euroina(sentit):
    """Sentit tekstiksi suomalaisittain: 123456 -> '1 234,56'."""
    merkki = '-' if sentit < 0 else ''
    s = abs(int(sentit))
    eurot, sentit_ = divmod(s, 100)
    ryhmat = '{:,}'.format(eurot).replace(',', ' ')
    return '%s%s,%02d' % (merkki, ryhmat, sentit_)
