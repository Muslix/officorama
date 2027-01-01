extends Node

const ORDNER := "res://assets/klaenge/"


func schleuse() -> void:
	spiele(ORDNER + "schleuse_" + str(randi_range(1, 3)) + ".wav")


func beginne() -> void:
	spiele(ORDNER + "loop_wind.wav")
	spiele(ORDNER + "music_hafen.wav")
	spiele(ORDNER + "rover_hupe.wav")
	spiele(ORDNER + "rover_motor.wav")
	spiele(ORDNER + "funk_ansage.aiff")
	spiele(ORDNER + "ui_klick.wav")
	spiele(ORDNER + "ui_fertig.wav")
	spiele(ORDNER + "funkspruch.wav")
