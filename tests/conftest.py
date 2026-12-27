import os

import pytest

from app import db

TEST_URL = os.environ.get("TEST_DATABASE_URL",
                          "postgresql://postgres@localhost:54329/brightpath_test")


@pytest.fixture(autouse=True)
def pinned_clock(monkeypatch):
    monkeypatch.setenv("BRIGHTPATH_NOW", "2026-03-05T17:00")


@pytest.fixture
def conn():
    with db.connect(TEST_URL) as c:
        db.recreate(c)
        c.execute("""INSERT INTO tutors VALUES ('T1','Ngoc Anh','Maths','-'), ('T2','Pham Duc','English','-');
                     INSERT INTO students SELECT 'S' || n, 'Student ' || n FROM generate_series(1, 9) n""")
        yield c
