from aiogram.fsm.state import State, StatesGroup


class PhotoStates(StatesGroup):
    waiting_single_photo = State()
    waiting_album = State()


class VideoStates(StatesGroup):
    selecting_quality = State()
    waiting_video = State()


class VideoNoteStates(StatesGroup):
    waiting_video = State()


class AudioStates(StatesGroup):
    waiting_mp3 = State()


class CompressStates(StatesGroup):
    selecting_level = State()
    waiting_file = State()


class TranscribeStates(StatesGroup):
    selecting_language = State()
    waiting_media = State()


class DownloadStates(StatesGroup):
    selecting_platform = State()
    waiting_url = State()


class GDriveStates(StatesGroup):
    waiting_url = State()


class AdminStates(StatesGroup):
    composing_broadcast  = State()
    confirming_broadcast = State()
    adding_admin         = State()
