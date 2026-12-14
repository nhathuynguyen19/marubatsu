import hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_gsc_file_exact():
    data=(ROOT/'frontend/google0a6a69bb6f8258bc.html').read_bytes()
    assert len(data)==53
    assert hashlib.sha256(data).hexdigest()=='47ab84f1dd6146e94a9814bae1478cd64790a64a09940d35acd1167cea78413f'
    assert 'google0a6a69bb6f8258bc.html' in (ROOT/'app/frontend.py').read_text()
def test_cando_54_exact():
    t=(ROOT/'frontend/src/content/gioi-thieu/index.html').read_text()
    assert t.count('class="card cando"')==54
    assert 'cando-pending' not in t.split('id="can-do"')[1].split('</section>')[0]
    for s in ['Nói món ăn, thức uống mình thích.','Mời nhau ăn uống bằng câu đơn giản.','Nói vị trí của nhà/phòng và mời bạn đến chơi.','Nói lịch trình và hẹn gặp bằng câu đơn giản.','Chuyến đi Okinawa','Lễ hội Nhật Bản','Mua sắm trực tuyến','Cuộc sống của mọi người']:
        assert s in t
    for s in ['thích và không thích','Gọi đồ ăn','gần xa','ở ga và rủ']:
        assert s not in t
