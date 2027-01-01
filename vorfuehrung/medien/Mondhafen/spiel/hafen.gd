extends Node2D
# Erfunden für die Vorführung: nennt, was die Mediathek beim Aufräumen als gebraucht erkennt.

const KISTE := "res://assets/sprites/dinge/kiste_%d.png"
const GEBAEUDE := "res://assets/sprites/gebaeude/%s_%s_color.png"


func lade_kiste(nummer: int) -> Texture2D:
	return load(KISTE % nummer)


func lade_gebaeude(art: String, zustand: String) -> Texture2D:
	return load(GEBAEUDE % [art, zustand])


func beginne() -> void:
	lade_gebaeude("kuppel", "build")
	lade_gebaeude("kuppel", "work")
	stelle_auf("rover")
	stelle_auf("schlepper")
	stelle_auf("lotse")
	stelle_auf("landung")
