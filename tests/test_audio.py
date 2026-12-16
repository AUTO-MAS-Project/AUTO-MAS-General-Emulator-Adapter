import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from auto_mas_core import BackgroundTaskGroup
from auto_mas_core.host import utils

from general_emulator_adapter.process import LaunchAudio


class LaunchAudioTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.group = BackgroundTaskGroup(
            Mock(),
            "test-audio",
            max_running=1,
            max_retained=1,
            execution_timeout=None,
            result_ttl=30,
        )
        self.audio = Mock(mute_once=AsyncMock(), restore_processes=AsyncMock())
        self.enterContext(patch.dict(vars(utils), audio=self.audio))
        self.enterContext(
            patch("general_emulator_adapter.process._audio_pids", return_value={1, 2})
        )

    async def test_waiting_for_sound_releases_background_slot(self):
        self.audio.mute_once.return_value = {1: False}
        record = await LaunchAudio.start(self.group, 1)
        self.assertTrue(await self.group.drain(timeout=1))
        await record.restore()
        self.audio.restore_processes.assert_awaited_once_with({1: False})
        self.assertTrue(record.timer.cancelled())

    async def test_cancel_during_mute_still_restores_original_audio(self):
        started = asyncio.Event()
        finish = asyncio.Event()

        async def mute(_pids):
            started.set()
            await finish.wait()
            return {1: True, 2: False}

        self.audio.mute_once.side_effect = mute
        record = await LaunchAudio.start(self.group, 1)
        await asyncio.wait_for(started.wait(), timeout=1)
        record.task.cancel()
        finish.set()
        await asyncio.wait_for(record.restore(), timeout=1)
        self.audio.restore_processes.assert_awaited_once_with({1: True, 2: False})
