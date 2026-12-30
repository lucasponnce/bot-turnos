from app.whatsapp.client import normalizar_numero_ar


def test_normalizar_numero_ar_quita_el_9():
    assert normalizar_numero_ar("5491100000000") == "541100000000"


def test_normalizar_numero_ar_no_modifica_otros():
    assert normalizar_numero_ar("14155551234") == "14155551234"
