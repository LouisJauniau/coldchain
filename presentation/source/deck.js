// Usage : node deck.js ../Presentation_coldchain.pptx   (paquets : pptxgenjs, sharp, jszip)
const path = require("path"), fs = require("fs");
const pptxgen = require("pptxgenjs"), sharp = require("sharp"), JSZip = require("jszip");
const OUT = process.argv[2], IMG = (f) => path.join(__dirname, "images", f);
const NOTES = JSON.parse(fs.readFileSync(path.join(__dirname, "notes.json"), "utf8"));
const LOTS = JSON.parse(fs.readFileSync(path.join(__dirname, "donnees", "series.json"), "utf8")).crash.lots;
const FONT = "Cambria", W = 13.333, H = 7.5, M = .66;
const THEME = { dk1: "0B2A5C", lt1: "FFFFFF", dk2: "07204A", lt2: "E8EEF6", accent1: "16588C", accent2: "38D1F7", accent3: "E8344E", accent4: "2F7FBF", accent5: "9FB6D3", accent6: "57D9A3", hlink: "38D1F7", folHlink: "9FB6D3" };

async function photo(nom, w, h, stops, { vertical = false, zone, saturation = .8, large = 1920 } = {}) {
  const px = large, py = Math.round(large * h / w), dir = vertical ? 'x1="0" y1="0" x2="0" y2="1"' : 'x1="0" y1="0" x2="1" y2="0"';
  const voile = `<svg xmlns="http://www.w3.org/2000/svg" width="${px}" height="${py}"><defs><linearGradient id="g" ${dir}>${stops.map(([o, a]) => `<stop offset="${o}" stop-color="#051838" stop-opacity="${a}"/>`).join("")}</linearGradient></defs><rect width="100%" height="100%" fill="url(#g)"/></svg>`;
  const src = zone ? sharp(IMG(nom)).extract(zone) : sharp(IMG(nom));
  const b = await src.resize(px, py, { fit: "cover" }).modulate({ saturation }).composite([{ input: Buffer.from(voile) }]).jpeg({ quality: 86 }).toBuffer();
  return "image/jpeg;base64," + b.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; pres.title = "Coldchain : surveiller des chambres froides en temps réel"; pres.author = "Louis Jauniau"; pres.company = "";
  pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
  const C = pres.SchemeColor, R = pres.ShapeType.rect, LINE = pres.ShapeType.line;
  const NAVY = C.text1, WHITE = C.background1, PALE = C.background2, BAND = C.accent1, CYAN = C.accent2, RED = C.accent3, SOFT = C.accent5, GREEN = C.accent6;

  const titre = (o) => ({ placeholder: { options: { name: "title", type: "title", fontFace: FONT, color: WHITE, margin: 0, align: "left", valign: "top", fontSize: 38, ...o }, text: "" } });
  const num = { x: 12.2, y: 7.02, w: .5, h: .28, fontSize: 11, color: SOFT, align: "right", fontFace: FONT };
  pres.defineSlideMaster({ title: "LARGE", background: { path: IMG("fond.jpg") }, objects: [titre({ x: M, y: .5, w: 12, h: .8 })], slideNumber: num });
  pres.defineSlideMaster({ title: "COLONNE", background: { path: IMG("fond.jpg") }, objects: [titre({ x: M, y: .5, w: 4.1, h: 1.9, fontSize: 31 })], slideNumber: num });
  pres.defineSlideMaster({ title: "COUVERTURE", background: { path: IMG("fond.jpg") }, objects: [titre({ x: 1.15, y: 1.45, w: 5.6, h: 1.2, fontSize: 70 })] });

  let s, n = 0;
  const insec = (t) => t.replace(/ ([?!:;%»$])/g, "\u00a0$1").replace(/([«–+×]) /g, "$1\u00a0").replace(/(\d) (\d{3}|h|min|s|°C)(?![a-zà-ÿ])/g, "$1\u00a0$2").replace(/(\d) (\d{3})/g, "$1\u00a0$2").replace(/ h (\d)/g, "\u00a0h\u00a0$1").replace(/'/g, "’");
  const page = (modele, t) => { s = pres.addSlide({ masterName: modele }); s.addNotes(NOTES[n++]); if (t) s.addText(insec(t), { placeholder: "title" }); };
  const r = (text, options = {}) => ({ text: insec(text), options });
  const texte = (t, x, y, w, h, o = {}) => s.addText(typeof t === "string" ? insec(t) : t, { isTextBox: true, margin: 0, color: WHITE, fontSize: 18, valign: "top", fontFace: FONT, x, y, w, h, ...o });
  const trait = (x, y, w, h, color = SOFT, width = 1) => s.addShape(LINE, { x, y, w, h, line: { color, width } });
  const image = (f, x, y, w, h, altText) => s.addImage({ path: IMG(f), x, y, w, h, altText, objectName: altText.slice(0, 40) });
  const plein = async (f, stops, altText, o) => s.addImage({ data: await photo(f, W, H, stops, o), x: 0, y: 0, w: W, h: H, altText, objectName: "Photo" });
  const credit = (t, o = {}) => texte("Photo : " + t + " (recadrée et teintée)", 6.8, 7.05, 5.3, .24, { fontSize: 9, color: WHITE, align: "right", valign: "middle", fill: { color: NAVY, transparency: 25 }, ...o });
  const retenir = (t) => texte(t, M, 6.42, 11, .5, { fontSize: 21, color: CYAN, valign: "middle" });

  // ---------- Personne 1 ----------
  // 1. Couverture
  page("COUVERTURE");
  await plein("photo_entrepot.jpg", [[0, .62], [.5, .3], [1, .05]], "Entrepôt frigorifique, avec des palettes sous des rangées de lampes", { saturation: .95 });
  credit("Walmart, Wikimedia Commons, CC BY 2.0");
  s.addShape(R, { x: .7, y: 1.05, w: 6.5, h: 5.4, fill: { color: NAVY, transparency: 14 }, objectName: "Panneau" });
  s.addText("Coldchain", { placeholder: "title" });
  texte([r("Une panne de froid annoncée "), r("2 h 52 avant la limite", { color: CYAN })], 1.15, 2.85, 5.6, 1.35, { fontSize: 29 });
  texte([r("Louis Jauniau", { breakLine: true }), r("Projet Streaming Data Processing, Université Paris Cité", { color: PALE })], 1.15, 5.3, 5.6, .75, { fontSize: 17, valign: "bottom" });

  // 2. Deux utilisateurs
  page("LARGE", "Deux personnes, deux décisions à prendre vite");
  const bandeau = async (f, x, alt, zone) => s.addImage({ data: await photo(f, 6.62, 2.35, [[0, .28], [1, .05]], { zone, large: 1300 }), x, y: 1.53, w: 6.62, h: 2.35, altText: alt, objectName: "Photo" });
  await bandeau("photo_armoires.jpg", 0, "Trois réfrigérateurs à vaccins avec leur affichage de température", { left: 0, top: 480, width: 2400, height: 852 });
  await bandeau("photo_groupe_froid.jpg", 6.71, "Chambre froide avec ses étagères et son groupe froid au plafond", { left: 0, top: 60, width: 1023, height: 363 });
  [[M, "L'opérateur de garde", "Mes produits sont-ils en danger ?", [["Décide de", "fermer, déplacer ou isoler"], ["Lit", "un statut et une consigne"], ["Réussi si", "prévenu avant la limite"]]],
   [7.12, "Le technicien", "Qu'est-ce qui est en panne ?", [["Décide de", "réparer le froid ou un capteur"], ["Lit", "la cause et l'heure de début"], ["Réussi si", "pas dérangé pour rien"]]]].forEach(([x, a, b, l]) => {
    texte(a, x, 4.05, 5.6, .5, { fontSize: 27, bold: true });
    texte(b, x, 4.57, 5.6, .4, { fontSize: 20, color: CYAN });
    l.forEach(([k, v], i) => { texte(k, x, 5.2 + i * .46, 1.6, .36, { fontSize: 17, color: SOFT }); texte(v, x + 1.65, 5.2 + i * .46, 4.1, .36, { fontSize: 17 }); });
  });
  credit("CDC Global, Wikimedia Commons, CC BY 2.0 ; USDA, domaine public", { x: 5.4, w: 6.7 });

  // 3. Simulateur calé
  page("COLONNE", "Des capteurs simulés, réglés sur une vraie chambre froide");
  texte("0,75 °C", M, 2.45, 4.1, 1.2, { fontSize: 76, bold: true, color: CYAN, valign: "middle" });
  texte("d'erreur moyenne, sur deux jours jamais vus", M, 3.72, 3.7, .75, { fontSize: 21 });
  trait(M, 4.72, 3.7, 0);
  texte([r("20 capteurs simulés", { bold: true, breakLine: true }), r("une mesure toutes les 5 s, cinq chambres", { color: PALE, breakLine: true }), r("617 613 vraies mesures", { bold: true, breakLine: true }), r("université de Hohenheim, 2024", { color: PALE })], M, 4.88, 3.9, 1.35, { fontSize: 16, paraSpaceAfter: 3 });
  image("calage.png", 4.95, .85, 7.95, 7.95 * 4.9 / 8.4, "Température de la vraie chambre et du simulateur sur 48 heures : les deux courbes se suivent");
  texte("Les pics : des portes ouvertes, aux mêmes heures dans les deux cas", 5.6, 5.55, 7.2, .35, { fontSize: 16, color: SOFT });
  retenir("Le simulateur permet de provoquer des pannes que les vraies données n'ont pas");

  // ---------- Personne 2 ----------
  // 4. Architecture
  page("LARGE", "Cinq briques, et un journal qui garde tout");
  const bx = [["Collecte", "Simulateur", "20", "capteurs"], ["File de messages", "Kafka", "3", "partitions"], ["Analyse", "Spark", "5", "requêtes"], ["Base de données", "TimescaleDB", "7", "tables"], ["Accès", "Grafana", "5 s", "entre deux lectures"]];
  const bw = 2.08, pas = (12.01 - bw) / 4;
  bx.forEach(([role, nom, v, u], i) => {
    const x = M + i * pas, k = i === 1;
    texte(role, x, 1.55, bw + .3, .32, { fontSize: 15, color: SOFT });
    s.addShape(R, { x, y: 1.95, w: bw, h: 1.0, fill: { color: k ? CYAN : BAND }, objectName: "Bloc " + nom });
    texte(nom, x, 1.95, bw, 1.0, { fontSize: 23, bold: true, align: "center", valign: "middle", color: k ? NAVY : WHITE });
    if (i < 4) s.addShape(LINE, { x: x + bw + .06, y: 2.45, w: pas - bw - .12, h: 0, line: { color: SOFT, width: 2, endArrowType: "triangle" }, objectName: "Flèche" });
    texte(v, x, 4.55, bw, .75, { fontSize: 46, bold: true, valign: "middle" });
    texte(u, x, 5.32, bw + .3, .35, { fontSize: 17, color: PALE });
  });
  const sous = (i, t, d) => {
    const x = M + i * pas;
    s.addShape(LINE, { x: x + bw / 2, y: 3.0, w: 0, h: .38, line: { color: SOFT, width: 2, endArrowType: "triangle" }, objectName: "Flèche" });
    texte([r(t, { bold: true, breakLine: true }), r(d, { color: SOFT })], x - .15, 3.45, bw + .3, .65, { fontSize: 15, align: "center" });
  };
  sous(1, "Messages refusés", "gardés avec la raison"); sous(2, "Fichiers Parquet", "stockage long terme");
  trait(M, 4.35, 12.01, 0);
  texte("Tout tourne sur un seul ordinateur, avec des logiciels gratuits et une commande : docker compose up", M, 5.88, 12, .35, { fontSize: 16, color: PALE });
  retenir("Kafka est la référence : tout le reste peut être recalculé à partir de lui");

  // 5. Question 1, frise à l'échelle : 14 minutes sur 12 pouces
  page("LARGE", "Quand est-ce définitif ? Deux minutes plus tard");
  const X = (m) => M + (m + 12) * 12 / 13;
  texte("2 min", M, 1.2, 5, 1.6, { fontSize: 96, bold: true, color: CYAN, valign: "middle" });
  texte([r("d'attente pour les retardataires", { fontSize: 21, breakLine: true }), r("Le réseau simulé retarde de 90 s au plus", { color: PALE })], M, 2.72, 5.2, .8, { fontSize: 17, paraSpaceAfter: 4 });
  [["À l'écran", "tout de suite, puis corrigé si un retard arrive"], ["Les décisions", "une seule fois, quand la minute est fermée"]].forEach(([a, b], i) => {
    const x = 6.5 + i * 3.2; trait(x, 1.6, 0, 1.55, i ? CYAN : SOFT, 2.5);
    texte([r(a, { bold: true, fontSize: 21, breakLine: true }), r(b, { color: PALE })], x + .2, 1.55, 2.75, 1.65, { fontSize: 18, paraSpaceAfter: 5 });
  });
  s.addShape(R, { x: X(-12), y: 4.35, w: X(-2) - X(-12), h: .62, fill: { color: BAND }, objectName: "Trop tard" });
  s.addShape(R, { x: X(-2), y: 4.35, w: X(0) - X(-2), h: .62, fill: { color: CYAN }, objectName: "Encore accepté" });
  texte("trop tard : écarté et compté", X(-9), 4.35, 6.2, .62, { fontSize: 18, valign: "middle", align: "center" });
  texte("accepté", X(-2), 4.35, X(0) - X(-2), .62, { fontSize: 18, bold: true, color: NAVY, valign: "middle", align: "center" });
  s.addShape(pres.ShapeType.ellipse, { x: X(-10) - .13, y: 4.53, w: .26, h: .26, fill: { color: RED }, objectName: "Mesure en retard" });
  texte("Mesure en retard de 10 min", X(-10) - .5, 3.88, 4, .35, { fontSize: 17, bold: true });
  texte("Watermark", X(-2) - 1.5, 3.88, 3, .35, { fontSize: 17, bold: true, color: CYAN, align: "center" });
  trait(X(-12), 5.3, 12, 0, SOFT, 1.25);
  [[-12, "– 12 min"], [-10, "– 10"], [-8, "– 8"], [-6, "– 6"], [-4, "– 4"], [-2, "– 2"], [0, "mesure la plus récente"]].forEach(([m, t]) => { trait(X(m), 5.23, 0, .14, SOFT, 1.25); texte(t, m === -12 ? M : X(m) - 1.1, 5.44, 2.2, .3, { fontSize: 14, color: SOFT, align: m === -12 ? "left" : "center" }); });
  retenir("L'heure qui compte est celle du capteur, pas celle de l'arrivée");

  // 6. Question 2
  page("COLONNE", "Quelle taille ? La mémoire reste plate");
  texte("1 700", M, 2.2, 4.1, 1.35, { fontSize: 88, bold: true, color: CYAN, valign: "middle" });
  texte("lignes en mémoire, après 677 000 mesures lues", M, 3.6, 3.8, .75, { fontSize: 21 });
  trait(M, 4.55, 3.7, 0);
  texte([r("Ce qui limite : ", { bold: true }), r("le watermark", { breakLine: true }), r("Débit : ", { bold: true }), r("4 mesures/s, 120 en accéléré", { breakLine: true }), r("Pointe : ", { bold: true }), r("54 900 lignes au tout début")], M, 4.75, 3.9, 1.6, { fontSize: 16, color: PALE, paraSpaceAfter: 4 });
  image("memoire.png", 5.0, .75, 7.8, 7.8 * 5.3 / 8.4, "Les mesures lues montent jusqu'à 677 000, les lignes en mémoire restent autour de 1 700");
  texte("Requête des décisions, séance du 27 décembre, temps réel écoulé", 5.35, 5.72, 7.3, .32, { fontSize: 14, color: SOFT });
  retenir("La mémoire dépend du nombre de chambres, pas de la durée");

  // 7. Question 3
  page("LARGE", "Et si ça tourne deux fois ? Rien ne change");
  texte("11 s", M, 1.3, 4.4, 1.75, { fontSize: 104, bold: true, color: CYAN, valign: "middle" });
  texte("pour rattraper 9 607 mesures, après une minute sans Spark", M, 3.05, 4.2, 1.1, { fontSize: 20 });
  const etiq = [], val = [];
  for (let t = -2; t < 3.49; t += 1 / 12) { const l = LOTS.filter((q) => q[0] >= t - 1e-9 && q[0] < t + 1 / 12 - 1e-9).reduce((a, q) => a + q[1], 0); etiq.push(String(Math.round(t * 12))); val.push(l); }
  if (Math.max(...val) !== 9607) throw new Error("lot de reprise : " + Math.max(...val));
  s.addChart(pres.charts.BAR, [{ name: "Mesures lues", labels: etiq, values: val }], { x: 5.3, y: 1.35, w: 7.5, h: 2.95, barDir: "col", chartColors: val.map((v) => v === 9607 ? "38D1F7" : "9FB6D3"), barGapWidthPct: 25, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 10000, valGridLine: { style: "none" }, catGridLine: { style: "none" }, catAxisHidden: true, showValue: false, showLegend: false, altText: "Mesures lues toutes les 5 secondes : environ 600, puis rien pendant l'arrêt, puis 9 607 d'un coup", objectName: "Mesures lues par lot" });
  const G = (t) => 5.52 + (t + 2) * 7.06 / 5.5;
  texte("9 607 d'un coup", G(1.45), 1.5, 2.6, .35, { fontSize: 17, bold: true, color: CYAN });
  texte("Spark tué", G(0), 3.45, G(1.15) - G(0), .35, { fontSize: 17, bold: true, align: "center" });
  texte("Mesures lues toutes les 5 secondes", 5.6, 4.33, 6, .3, { fontSize: 14, color: SOFT });
  trait(M, 4.82, 12, 0);
  [["Kafka", "garde les mesures en attente"], ["Le checkpoint", "dit où reprendre le travail"], ["L'identifiant", "écarte un message répété"], ["L'écriture", "remplace la ligne existante"]].forEach(([a, b], i) => texte([r(a, { bold: true, fontSize: 19, breakLine: true }), r(b, { color: PALE })], M + i * 3.05, 5.02, 2.75, 1.1, { fontSize: 16, paraSpaceAfter: 3 }));
  retenir("Un lot peut être refait : le résultat est écrit une seule fois");

  // ---------- Personne 3 ----------
  // 8. Règles
  page("COLONNE", "L'humidité trahit la porte bien avant la température");
  texte("4 min", M, 2.45, 4.1, 1.35, { fontSize: 88, bold: true, color: CYAN, valign: "middle" });
  texte("pour voir une vraie porte ouverte, 36 fois sur 42", M, 3.85, 3.8, .75, { fontSize: 21 });
  trait(M, 4.8, 3.7, 0);
  texte([r("Panne de froid : ", { bold: true }), r("plus chaud que d'habitude, et ça dure", { breakLine: true }), r("Capteur en défaut : ", { bold: true }), r("mis de côté, la chambre reste surveillée")], M, 4.97, 3.8, 1.3, { fontSize: 16, color: PALE, paraSpaceAfter: 5 });
  image("ouverture.png", 5.0, .8, 7.75, 7.75 * 1026 / 1669, "Vraie ouverture de 30 minutes : l'humidité atteint 100 % en quelques minutes, la température monte lentement");
  texte("Une vraie ouverture de 30 minutes, le 10 septembre 2024", 5.6, 5.92, 7.1, .32, { fontSize: 14, color: SOFT });
  retenir("Un petit modèle appris sur 56 vraies ouvertures reconnaît le saut");

  // 9. Panne de froid
  page("LARGE", "Panne de froid : 2 h 52 pour agir avant la limite");
  const fw = 8.35, fh = fw * 512 / 2544, fX = 1.62;
  const gw = 11.1, gh = gw * 512 / 2544;
  image("panne.png", fX - .05, 1.5, gw, gh, "300 minutes depuis la coupure du froid : 172 en cyan entre l'annonce et la limite, 66 en rouge hors de la limite");
  ["Heure 1", "Heure 2", "Heure 3", "Heure 4", "Heure 5"].forEach((t, i) => texte(t, M, 1.5 + gh * (14 + 13 + i * 92 + 33) / 512 - .16, .9, .32, { fontSize: 15, color: SOFT, valign: "middle" }));
  texte([r("Une case, une minute de la chambre des légumes "), r("depuis la coupure du froid (séance simulée).", { color: PALE })], M, 3.88, 12, .35, { fontSize: 16 });
  [["1 h 02", "pour annoncer la panne, à 6,3 °C", WHITE, 0, 1.8, 2.0], ["2 h 52", "entre l'annonce et la limite de 8 °C", CYAN, 3.95, 2.0, 2.0], ["8 min", "d'erreur au début : « porte ouverte »", WHITE, 8.4, 1.8, 1.85]].forEach(([a, b, c, dx, l, t]) => {
    texte(a, M + dx, 4.62, l, .9, { fontSize: 42, bold: true, color: c, valign: "middle" });
    texte(b, M + dx + l, 4.62, t, .9, { fontSize: 16, valign: "middle" });
  });
  texte("Sur 100 pannes simulées, 85 sont annoncées avant la limite.", M, 5.78, 12, .35, { fontSize: 17, color: PALE });
  retenir("Le système compare à l'habitude, il n'attend pas que la limite soit franchie");

  // 10. Fausses alertes
  page("COLONNE", "Sept fois moins de fausses alertes qu'avant");
  texte("0,34", M, 2.1, 4.1, 1.35, { fontSize: 88, bold: true, color: CYAN, valign: "middle" });
  texte("fausse alerte par chambre et par jour", M, 3.5, 3.6, .75, { fontSize: 21 });
  trait(M, 4.45, 3.7, 0);
  texte([r("Le prix : ", { bold: true }), r("porte vue en 4 min, pas 3", { breakLine: true }), r("Panne de froid : ", { bold: true }), r("57 min au lieu de 98", { breakLine: true }), r("Vraie chambre : ", { bold: true }), r("0,33 par jour")], M, 4.62, 3.9, 1.5, { fontSize: 16, color: PALE, paraSpaceAfter: 5 });
  const u = 6.9 / 1348;
  texte([r("Première version ", { bold: true }), r("362", { bold: true, color: RED, fontSize: 32 })], 5.75, .42, 6.9, .6, { fontSize: 19, valign: "middle" });
  image("fausses_v1.png", 5.7, 1.02, 6.9, 786 * u, "362 fausses alertes avec la première version");
  texte([r("Version actuelle ", { bold: true }), r("51", { bold: true, color: RED, fontSize: 32 })], 5.75, 5.0, 3.2, .6, { fontSize: 19, valign: "middle" });
  image("fausses_v2.png", 5.7, 5.5, 6.9, 148 * u, "51 fausses alertes avec la version actuelle");
  retenir("Une alarme qui sonne pour rien finit par ne plus être écoutée");
  texte("Une case = une fausse alerte (150 jours simulés)", 8.4, 5.12, 4.15, .35, { fontSize: 14, color: SOFT, align: "right", valign: "middle" });

  // ---------- Personne 4 ----------
  // 11. Démo : frise de 5 minutes à l'échelle
  page("LARGE");
  await plein("photo_entrepot.jpg", [[0, .9], [.6, .8], [1, .72]], "Entrepôt frigorifique, très assombri", { saturation: .7 });
  s.addText(insec("Démo : ouvrir une porte, puis tuer Spark"), { placeholder: "title" });
  const T = (m) => M + m * 12 / 5;
  [[0, "30 s", "pour voir WARNING, « fermer la porte »", CYAN], [5.2, "30 s", "d'arrêt brutal de Spark", RED], [9.3, "0", "décision différente à la fin", CYAN]].forEach(([, a, b, c], i) => {
    texte(a, M + i * 4.15, 1.45, 3.6, 1.05, { fontSize: 66, bold: true, color: c, valign: "middle" });
    texte(b, M + i * 4.15, 2.52, 3.5, .7, { fontSize: 19 });
  });
  const etapes = [[.4, 1.4, CYAN, "Porte ouverte", "inject door_open"], [1.65, 2, SOFT, "Doublon, retard", "inject late_event"], [2.6, 3.1, RED, "Spark tué", "kill, puis start"], [4, 4.35, CYAN, "Vérification", "verify"]];
  etapes.forEach(([a, b, c, t, cmd]) => {
    s.addShape(R, { x: T(a), y: 4.35, w: T(b) - T(a), h: .42, fill: { color: c }, objectName: t });
    texte([r(t, { bold: true, breakLine: true }), { text: cmd, options: { color: SOFT, fontSize: 14 } }], T(a), 3.62, 2.3, .65, { fontSize: 17 });
  });
  trait(M, 5.05, 12, 0, SOFT, 1.25);
  [0, 1, 2, 3, 4, 5].forEach((m) => { trait(T(m), 4.98, 0, .14, SOFT, 1.25); texte(m ? m + " min" : "départ", m === 0 ? M : m === 5 ? T(5) - 1.6 : T(m) - .8, 5.2, 1.6, .3, { fontSize: 14, color: SOFT, align: m === 0 ? "left" : m === 5 ? "right" : "center" }); });
  texte("Horloge simulée 30 fois plus rapide : une demi-heure de porte ouverte dure une minute", M, 5.75, 11.5, .35, { fontSize: 16, color: PALE });
  retenir("À l'écran : localhost:3000/d/coldchain");
  credit("Walmart, Wikimedia Commons, CC BY 2.0");

  // 12. Preuve
  page("LARGE", "Une seule moyenne diffère sur 53 261");
  const pw = 12.0, ph = pw * 1340 / 4000, py = 1.35;
  image("preuve.png", M, py, pw, ph, "53 261 cases, une par minute et par capteur, dont une seule en rouge");
  const fx = M + .406 * pw, fy = py + .7493 * ph;
  s.addShape(R, { x: fx + .3, y: fy - .24, w: 4.35, h: .48, fill: { color: NAVY }, objectName: "Étiquette" });
  texte("envoyée exprès avec 10 min de retard", fx + .42, fy - .24, 4.2, .48, { fontSize: 17, bold: true, valign: "middle" });
  texte([r("Une case, une minute d'un capteur. "), r("Recalcul indépendant : tout Kafka relu, sans Spark, malgré l'arrêt brutal.", { color: PALE })], M, 5.5, 12, .35, { fontSize: 16 });
  texte([r("29 incidents sur 29 ", { bold: true }), r("identiques, à la minute près", { color: PALE })], M, 5.92, 12, .35, { fontSize: 17 });
  retenir("Aucune perte cachée, aucun message compté deux fois");

  // 13. Conclusion
  page("LARGE");
  await plein("photo_vaccins.jpg", [[0, .95], [.5, .86], [.68, .3], [1, .08]], "Caisses de vaccins dans une chambre froide", { saturation: .9 });
  s.addText("Ce qu'il faut retenir".replace("'", "’"), { placeholder: "title" });
  const bloc = (t, l, y, c) => { trait(M, y + .05, 0, .55 + l.length * .45, c, 4); texte(t, M + .3, y, 7, .5, { fontSize: 27, bold: true, color: c }); texte(l.map((q, i) => r(q, { breakLine: i < l.length - 1 })), M + .3, y + .62, 7.2, l.length * .45, { fontSize: 19, paraSpaceAfter: 5 }); };
  bloc("Solide", ["Un arrêt brutal ne change aucune décision", "Une panne nommée, avec la première chose à faire"], 1.6, GREEN);
  bloc("Encore fragile", ["Aucune vraie panne de froid dans les données", "Une panne sur quatre aussi prise pour une porte ouverte", "Une seule machine, et l'alerte n'appelle personne"], 3.65, RED);
  texte([r("Merci. "), r("Vos questions ?", { color: CYAN })], M, 6.15, 7.5, .65, { fontSize: 32, valign: "middle" });
  credit("Governo do Estado de São Paulo, Wikimedia Commons, CC BY 2.0", { x: 6.3, w: 5.8 });

  // 14. Secours
  page("LARGE", "Secours : la démo déjà filmée");
  const cv = "image/png;base64," + fs.readFileSync(IMG("demo_secours.png")).toString("base64");
  s.addMedia({ type: "video", path: IMG("demo_secours.mp4"), x: 2.0, y: 1.4, w: 8.6, h: 8.6 * 9 / 16, cover: cv, objectName: "Démo filmée" });
  retenir("À lancer seulement si la démo en direct échoue (1 min 15, avec le son)");

  await pres.writeFile({ fileName: OUT });
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  for (const f of Object.keys(zip.files)) {
    if (/theme\/theme\d+\.xml$/.test(f)) {
      let t = await zip.file(f).async("string");
      for (const [k, v] of Object.entries(THEME)) t = t.replace(new RegExp(`<a:${k}>.*?</a:${k}>`, "s"), `<a:${k}><a:srgbClr val="${v}"/></a:${k}>`);
      zip.file(f, t.replace(/<a:latin typeface="[^"]*"/g, `<a:latin typeface="${FONT}"`));
    } else if (/slides\/slide\d+\.xml$/.test(f)) {
      let t = await zip.file(f).async("string");
      t = t.replace("</p:clrMapOvr>", '</p:clrMapOvr><p:transition spd="med"><p:fade/></p:transition>');
      if (/name="Démo filmée"/.test(t)) t = t.replace(/name="Démo filmée" descr="[^"]*"/, 'name="Démo filmée"').replace('name="Démo filmée"', 'name="Démo filmée" descr="Vidéo de la démo : porte ouverte, panne de froid, arrêt de Spark"');
      zip.file(f, t);
    }
  }
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("ok", n, "slides");
})().catch((e) => { console.error(e); process.exit(1); });
