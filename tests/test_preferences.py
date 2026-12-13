import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from preferences import CustomerPreferences


class CustomerPreferencesTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / "personal" / "preferences.json"

    def test_guest_name_and_independent_in_memory_profiles(self):
        profile = CustomerPreferences()
        changes = []
        profile.displayNameChanged.connect(lambda: changes.append(profile.displayName))
        self.assertEqual(profile.displayName, "")
        self.assertTrue(profile.saveName("  Анна   Ли  "))
        self.assertTrue(profile.saveName("Анна Ли"))
        self.assertTrue(profile.toggleFavorite(4))
        self.assertEqual(CustomerPreferences().displayName, "")
        self.assertEqual(CustomerPreferences().favorites, [])
        self.assertTrue(profile.saveName("   "))
        self.assertEqual(changes, ["Анна Ли", ""])

    def test_favorites_survive_reopening_and_cannot_be_mutated_from_outside(self):
        profile = CustomerPreferences(self.path)
        changes = []
        profile.favoritesChanged.connect(lambda: changes.append(profile.favorites))
        self.assertTrue(profile.toggleFavorite(2))
        self.assertTrue(profile.toggleFavorite(1))
        self.assertTrue(profile.saveName("Юлия"))
        profile.favorites.clear()
        self.assertEqual(profile.favorites, [2, 1])
        self.assertTrue(profile.toggleFavorite(2))
        self.assertEqual(changes, [[2], [2, 1], [1]])
        loaded = CustomerPreferences(self.path)
        self.assertEqual(loaded.displayName, "Юлия")
        self.assertEqual(loaded.favorites, [1])

    def test_invalid_input_never_replaces_saved_values(self):
        profile = CustomerPreferences(self.path)
        errors = []
        profile.error.connect(errors.append)
        self.assertTrue(profile.saveName("Я" * 32))
        original = self.path.read_bytes()
        for name in ("Я" * 33, "а\nб", "c\x00", "\u202e"):
            self.assertFalse(profile.saveName(name))
        for value in (True, 0, -1, 2**31):
            self.assertFalse(profile.toggleFavorite(value))
        self.assertEqual(len(errors), 8)
        self.assertEqual(profile.displayName, "Я" * 32)
        self.assertEqual(profile.favorites, [])
        self.assertEqual(self.path.read_bytes(), original)

    def test_damaged_profile_is_preserved(self):
        self.path.parent.mkdir()
        for data in ("{", '{"displayName":"Анна","favorites":[true]}'):
            self.path.write_text(data, encoding="utf-8")
            profile = CustomerPreferences(self.path)
            self.assertEqual(profile.displayName, "")
            self.assertEqual(profile.favorites, [])
            self.assertFalse(profile.toggleFavorite(1))
            self.assertEqual(self.path.read_text(encoding="utf-8"), data)

    def test_failed_write_keeps_previous_state(self):
        profile = CustomerPreferences(self.path)
        errors = []
        profile.error.connect(errors.append)
        self.path.mkdir(parents=True)
        self.assertFalse(profile.saveName("Юлия"))
        self.assertFalse(profile.toggleFavorite(1))
        self.assertEqual(len(errors), 2)
        self.assertEqual(profile.displayName, "")
        self.assertEqual(profile.favorites, [])
