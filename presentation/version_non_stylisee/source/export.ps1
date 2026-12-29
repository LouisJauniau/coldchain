param($entree, $sortie)   # chemins complets
$app = New-Object -ComObject PowerPoint.Application
$p = $app.Presentations.Open($entree, -1, 0, 0)   # lecture seule, sans fenêtre
$p.SaveAs($sortie, 32)                            # 32 = PDF
$p.Close()
if ($app.Presentations.Count -eq 0) { $app.Quit() }   # ne ferme pas les fichiers de l'utilisateur
