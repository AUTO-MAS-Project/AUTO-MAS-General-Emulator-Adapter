import unittest

from auto_mas_core import ConfigCollection

from general_emulator_adapter.config import GeneralDevice, GeneralGame
from general_emulator_adapter.control import Control


class CreateInstanceTest(unittest.IsolatedAsyncioTestCase):
    async def test_adding_a_connection_preserves_old_opaque_instance_ids(self):
        games = ConfigCollection.build([GeneralGame])
        await games.activate()
        game_uid = games.add(GeneralGame)
        await games.commit()
        game = games[game_uid]
        old_uid = game.devices.add(
            GeneralDevice,
            payload={
                "info": {
                    "index": "serial-alpha",
                    "name": "现有连接",
                    "adb_address": "192.0.2.10:5555",
                }
            },
        )
        await game.devices.commit()

        new_uid = await Control(config=game).create_instance("新连接")

        self.assertNotEqual(old_uid, new_uid)
        self.assertEqual(set(game.devices.keys()), {old_uid, new_uid})
        old = game.devices[old_uid].info
        new = game.devices[new_uid].info
        self.assertEqual(
            (old.index, old.name, old.adb_address),
            ("serial-alpha", "现有连接", "192.0.2.10:5555"),
        )
        self.assertEqual(new.name, "新连接")
        self.assertNotEqual(new.index, old.index)
