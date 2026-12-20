from app.whatsapp.client import normalizar_numero_ar


def test_normalizar_numero_ar_quita_el_9():
    assert normalizar_numero_ar("5493534211524") == "543534211524"


def test_normalizar_numero_ar_no_modifica_otros():
    assert normalizar_numero_ar("16315551181") == "16315551181"
