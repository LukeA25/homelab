def test_estimate_migration(tmp_path, monkeypatch):
    from app import db, main
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "homework.db")
    db.init_db()
    db.init_db()
    item = main.create_assignment(main.AssignmentCreate(courseCode="CS 4249", title="Fixture", due="2099-01-01T22:00"))
    value = main.update_assignment(item["id"], main.AssignmentUpdate(estimateMinutes=30, done=True))
    assert value["done"] and value["estimateMinutes"] == 30
