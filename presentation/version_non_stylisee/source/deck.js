// Usage : node deck.js <sortie.pptx>   (figures/, images/ et donnees/ à côté de ce fichier)
const path = require("path"), fs = require("fs");
const pptxgen = require("pptxgenjs"), sharp = require("sharp"), JSZip = require("jszip");
const React = require("react"), { renderToStaticMarkup } = require("react-dom/server"), Fa = require("react-icons/fa");
const OUT = process.argv[2], FONT = "Cambria";
const FIG = (f) => path.join(__dirname, "figures", f), IMG = (f) => path.join(__dirname, "images", f);
const PIED = "Coldchain  |  Streaming Data Processing, 2026-2027";
const DATA = (f) => fs.readFileSync(path.join(__dirname, "donnees", f), "utf8");
const csv = (f) => { const [t, ...l] = DATA(f).trim().split(/\r?\n/).map((x) => x.split(",")); return l.map((v) => Object.fromEntries(t.map((k, i) => [k, v[i]]))); };
const THEME = { dk1: "0B2A5C", lt1: "FFFFFF", dk2: "07204A", lt2: "E8EEF6", accent1: "16588C", accent2: "38D1F7", accent3: "E8344E", accent4: "2F7FBF", accent5: "9FB6D3", accent6: "57D9A3", hlink: "38D1F7", folHlink: "9FB6D3" };
const HEX = { soft: THEME.accent5, cyan: THEME.accent2, red: THEME.accent3 };

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; pres.title = "Coldchain : surveiller des chambres froides en temps réel"; pres.company = ""; pres.author = "Louis Jauniau";
  pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
  const C = pres.SchemeColor, R = pres.ShapeType.rect, O = pres.ShapeType.ellipse, L = pres.ShapeType.line;
  const NAVY = C.text1, WHITE = C.background1, DEEP = C.text2, PALE = C.background2, BAND = C.accent1, CYAN = C.accent2, RED = C.accent3, MID = C.accent4, SOFT = C.accent5, GREEN = C.accent6;

  // ---------- modèles de diapo ----------
  const titreOpt = (o) => ({ placeholder: { options: { name: "title", type: "title", fontFace: FONT, color: WHITE, margin: 0, align: "left", ...o }, text: "" } });
  pres.defineSlideMaster({
    title: "CONTENU", background: { color: NAVY },
    objects: [
      { rect: { x: 12.86, y: 0, w: 0.473, h: 6.93, fill: { color: BAND } } },
      { rect: { x: 0, y: 6.93, w: 13.333, h: 0.57, fill: { color: BAND } } },
      { rect: { x: 12.86, y: 6.93, w: 0.473, h: 0.57, fill: { color: DEEP } } },
      { text: { text: PIED, options: { x: 0.55, y: 7.03, w: 6.8, h: 0.36, fontSize: 11, fontFace: FONT, color: PALE, margin: 0, valign: "middle" } } },
      titreOpt({ x: 0.55, y: 0.32, w: 12, h: 0.95, fontSize: 38, valign: "middle" }),
    ],
    slideNumber: { x: 12.86, y: 7.03, w: 0.47, h: 0.36, fontSize: 10, fontFace: FONT, color: WHITE, align: "center" },
  });
  pres.defineSlideMaster({ title: "COUVERTURE", background: { color: NAVY }, objects: [titreOpt({ x: 0.75, y: 1.75, w: 10.6, h: 1.5, fontSize: 60, valign: "bottom" })] });

  // ---------- boîte à outils ----------
  let s;
  // typographie française : apostrophe courbe, espaces insécables
  const insec = (t) => t.replace(/'/g, "’").replace(/ ([?!:;%»])/g, "\u00a0$1").replace(/« /g, "«\u00a0").replace(/(\d) (\d{3})\b/g, "$1\u00a0$2");
  const r = (text, options = {}) => ({ text: insec(text), options });          // un morceau de texte
  const fort = (t) => r(t, { bold: true, color: CYAN });                       // morceau important
  const nav = (t, o = {}) => r(t, { color: NAVY, ...o });                      // morceau sur fond blanc
  const page = (modele, t) => { s = pres.addSlide({ masterName: modele }); if (t) s.addText(insec(t), { placeholder: "title" }); };
  const texte = (t, x, y, w, h, o = {}) => s.addText(typeof t === "string" ? insec(t) : t, { isTextBox: true, margin: 0, color: WHITE, fontSize: 15, fontFace: FONT, valign: "top", x, y, w, h, ...o });
  const milieu = (t, x, y, w, h, o = {}) => texte(t, x, y, w, h, { valign: "middle", ...o });
  const carte = (x, y, w, h, nom, fond = BAND) => s.addShape(R, { x, y, w, h, fill: { color: fond }, objectName: nom });
  const entete = (t, x, y, w) => milieu(t, x, y, w, 0.42, { fill: { color: WHITE }, color: NAVY, fontSize: 16, align: "center" });
  const panneau = (t, x, y, w, h) => { entete(t, x, y, w); carte(x, y + 0.42, w, h - 0.42, t); }; // en-tête blanc + corps bleu
  const bandeau = (runs, y = 5.9) => { carte(0.55, y, 12.05, 0.72, "Bandeau"); milieu(runs, 0.75, y, 11.65, 0.72, { fontSize: 19 }); };
  const credit = (t) => milieu(t, 7.4, 7.03, 5.3, 0.36, { fontSize: 9, color: PALE, align: "right", objectName: "Crédit" });
  const fleche = (x1, y1, x2, y2, color, width = 1.75, o = {}) => s.addShape(L, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, flipV: y2 < y1, line: { color, width, endArrowType: "triangle", ...o }, objectName: "Flèche" });
  const icone = async (Comp, x, y, d, couleur = "FFFFFF", nom = "Icône") => {
    const svg = renderToStaticMarkup(React.createElement(Comp, { color: "#" + couleur, size: "256" }));
    s.addImage({ data: "image/png;base64," + (await sharp(Buffer.from(svg)).png().toBuffer()).toString("base64"), x, y, w: d, h: d, objectName: nom, altText: nom });
  };
  const rond = async (Comp, x, y, d, fond = WHITE, couleur = THEME.dk1, nom = "Icône") => { s.addShape(O, { x, y, w: d, h: d, fill: { color: fond }, objectName: nom + " fond" }); await icone(Comp, x + d / 4, y + d / 4, d / 2, couleur, nom); };
  // image entière dans une boîte, centrée, jamais déformée
  const ajuster = async (f, x, y, w, h, alt) => { const m = await sharp(f).metadata(), k = Math.min(w / m.width, h / m.height), iw = m.width * k, ih = m.height * k; s.addImage({ path: f, x: x + (w - iw) / 2, y: y + (h - ih) / 2, w: iw, h: ih, altText: alt, objectName: alt.slice(0, 40) }); };
  // figure du papier : toujours sur une carte blanche, avec sa source en pied de page
  const figure = async (f, x, y, w, h, alt) => { carte(x, y, w, h, "Cadre blanc", WHITE); await ajuster(FIG(f), x + 0.08, y + 0.08, w - 0.16, h - 0.16, alt); };
  // photo recadrée pour remplir une zone, assombrie par un voile (en %). zone : partie gardée, en fractions [gauche, haut, largeur, hauteur]
  const photo = async (f, x, y, w, h, voile, alt, zone = [0, 0, 1, 1]) => {
    const m = await sharp(IMG(f)).metadata();
    const b = await sharp(IMG(f)).extract({ left: Math.round(zone[0] * m.width), top: Math.round(zone[1] * m.height), width: Math.floor(zone[2] * m.width), height: Math.floor(zone[3] * m.height) }).resize(1920, Math.round(1920 * h / w), { fit: "cover" }).jpeg({ quality: 86 }).toBuffer();
    s.addImage({ data: "image/jpeg;base64," + b.toString("base64"), x, y, w, h, altText: alt, objectName: "Photo" });
    s.addShape(R, { x, y, w, h, fill: { color: NAVY, transparency: 100 - voile }, objectName: "Voile" });
  };
  // graphique natif : barres depuis zéro, valeurs affichées, sans grille ni axe vertical
  const barres = (series, x, y, w, h, couleurs, alt, o = {}) => s.addChart(pres.charts.BAR, series, { x, y, w, h, barDir: "col", barGrouping: "clustered", chartColors: couleurs, showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", dataLabelColor: "FFFFFF", dataLabelFontSize: 15, dataLabelFontFace: FONT, catAxisLabelColor: "FFFFFF", catAxisLabelFontSize: 14, catAxisLabelFontFace: FONT, valAxisHidden: true, valAxisMinVal: 0, valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: series.length > 1, legendPos: "t", legendColor: "FFFFFF", legendFontSize: 14, legendFontFace: FONT, barGapWidthPct: 60, altText: alt, objectName: alt.slice(0, 40), ...o });

  // ---------- ajouts au kit ----------
  // graphique natif en courbes. boite = zone de tracé, en fractions du graphique : sert à poser des repères au bon endroit
  const courbes = (series, x, y, w, h, couleurs, alt, o = {}) => s.addChart(pres.charts.LINE, series, { x, y, w, h, chartColors: couleurs, lineSize: 2.5, lineDataSymbol: "none", layout: { x: .08, y: .05, w: .9, h: .8 }, catAxisLabelColor: "FFFFFF", catAxisLabelFontSize: 14, catAxisLabelFontFace: FONT, valAxisLabelColor: "FFFFFF", valAxisLabelFontSize: 14, valAxisLabelFontFace: FONT, valAxisLineShow: false, valGridLine: { color: "4C86BD", size: .5 }, catGridLine: { style: "none" }, catAxisLineShow: true, showLegend: false, altText: alt, objectName: alt.slice(0, 40), ...o });
  const legende = (items, x, y) => items.forEach(([t, c, w]) => { s.addShape(R, { x, y: y + .13, w: .32, h: .07, fill: { color: c }, objectName: "Légende" }); milieu(t, x + .42, y, w, .33, { fontSize: 14 }); x += w + .62; });
  const ligneIcone = async (Ic, t, x, y, w, h = .56, o = {}) => { await rond(Ic, x, y + (h - .5) / 2, .5); milieu(t, x + .68, y, w - .68, h, { fontSize: 15, ...o }); };
  const chiffre = (v, t, x, y, w, h, c = CYAN) => { carte(x, y, w, h, v); milieu(v, x + .2, y + .08, w - .4, .64, { fontSize: 32, bold: true, color: c }); texte(t, x + .2, y + .77, w - .4, h - .82, { fontSize: 15 }); };

  // ---------- 1. couverture ----------
  page("COUVERTURE");
  await photo("photo_entrepot.jpg", 0, 0, 13.333, 7.5, 74, "Un entrepôt frigorifique vu de l'intérieur");
  s.addText("Coldchain", { placeholder: "title" });
  texte([r("Surveiller des chambres froides "), fort("en temps réel")], .75, 3.35, 11.8, .6, { fontSize: 26 });
  texte("Kafka, Spark Structured Streaming, TimescaleDB et Grafana", .75, 4.1, 11, .4, { fontSize: 18, color: PALE });
  texte("Louis Jauniau  |  Université Paris Cité  |  Streaming Data Processing", .75, 6.4, 11, .35);
  texte("Photo : Walmart, Wikimedia Commons, CC BY 2.0", 8.2, 7.05, 4.8, .3, { fontSize: 9, color: PALE, align: "right", objectName: "Crédit" });

  // ---------- 2. le besoin ----------
  page("CONTENU", "Un entrepôt, cinq chambres, deux utilisateurs");
  for (const [i, [Ic, t, q, l]] of [[Fa.FaUserClock, "L'opérateur de garde", "Mes produits sont-ils en danger ?", [["Décide de", "fermer, déplacer ou isoler"], ["Lit", "un statut et une consigne"], ["Réussi si", "prévenu avant la limite"]]],
    [Fa.FaTools, "Le technicien", "Qu'est-ce qui est en panne ?", [["Décide de", "réparer le froid ou un capteur"], ["Lit", "la cause et l'heure de début"], ["Réussi si", "pas dérangé pour rien"]]]].entries()) {
    const x = .55 + i * 6.15; panneau(t, x, 1.42, 5.9, 2.78);
    await rond(Ic, x + .25, 2.02, .8); milieu(q, x + 1.3, 2.02, 4.4, .8, { fontSize: 18, bold: true, color: CYAN });
    l.forEach(([a, b], k) => { milieu(a, x + .25, 2.98 + k * .37, 1.1, .35, { color: SOFT }); milieu(b, x + 1.3, 2.98 + k * .37, 4.4, .35, { fontSize: 16 }); });
  }
  entete("Les chambres et leur plage autorisée", .55, 4.42, 12.05);
  for (const [i, [Ic, t, v]] of [[Fa.FaSnowflake, "Congélateur A", "−26 à −18 °C"], [Fa.FaIceCream, "Congélateur B", "−29 à −20 °C"], [Fa.FaCheese, "Produits laitiers", "1 à 6 °C"], [Fa.FaCarrot, "Fruits et légumes", "2 à 8 °C"], [Fa.FaSyringe, "Vaccins", "2 à 8 °C"]].entries()) {
    const x = .55 + i * 2.45; carte(x, 4.84, 2.25, 1.78, t);
    await icone(Ic, x + .88, 5.0, .5, "FFFFFF", t);
    milieu(t, x + .05, 5.6, 2.15, .4, { fontSize: 16, bold: true, align: "center" }); milieu(v, x + .05, 6.02, 2.15, .4, { fontSize: 17, color: CYAN, align: "center" });
  }

  // ---------- 3. les données ----------
  page("CONTENU", "Des capteurs simulés, réglés sur du réel");
  const cal = JSON.parse(DATA("calage.json")), heures = cal.mesure.map((_, i) => `${i * cal.pas_min / 60} h`);
  panneau("Température : 48 heures jamais vues pendant le réglage", .55, 1.42, 7.75, 4.3);
  legende([["Vraie chambre froide", SOFT, 1.9], ["Simulateur", CYAN, 1.2]], .85, 1.93);
  courbes([{ name: "Vraie chambre froide", labels: heures, values: cal.mesure }, { name: "Simulateur", labels: heures, values: cal.modele }], .65, 2.25, 7.55, 3.4, [HEX.soft, HEX.cyan], "Température de la vraie chambre et du simulateur sur 48 heures : les deux courbes se suivent", { valAxisMinVal: 4, valAxisMaxVal: 14, valAxisMajorUnit: 2, valAxisLabelFormatCode: '0" °C"', catAxisLabelFrequency: 180, lineSize: 2, layout: { x: .1, y: .04, w: .88, h: .82 } });
  chiffre("0,75 °C", "d'erreur moyenne entre le simulateur et la vraie chambre", 8.55, 1.42, 4.05, 1.47);
  chiffre("617 613", "vraies mesures, publiées par l'université de Hohenheim", 8.55, 3.04, 4.05, 1.47);
  carte(8.55, 4.66, 4.05, 1.06, "Capteurs"); await rond(Fa.FaThermometerHalf, 8.72, 4.92, .54, WHITE, THEME.dk1, "Capteurs");
  milieu("20 capteurs simulés, une mesure toutes les 5 s", 9.45, 4.66, 3.05, 1.06, { fontSize: 15 });
  bandeau([fort("Pourquoi simuler : "), r("pour provoquer une panne et connaître son heure exacte")]);

  // ---------- 4. architecture ----------
  page("CONTENU", "L'architecture : du capteur à l'écran");
  panneau("Le trajet d'une mesure", .55, 1.42, 12.05, 2.62);
  for (const [i, [Ic, t, d]] of [[Fa.FaThermometerHalf, "Simulateur", "20 capteurs, une mesure toutes les 5 s"], [Fa.FaStream, "Kafka", "3 partitions, garde les messages 7 jours"], [Fa.FaCogs, "Spark", "trie, calcule et décide, sans arrêt"], [Fa.FaDatabase, "TimescaleDB", "une base PostgreSQL pour séries de temps"], [Fa.FaChartLine, "Grafana", "relit la base toutes les 5 s"]].entries()) {
    const x = .7 + i * 2.4;
    await rond(Ic, x + .67, 1.98, .82, i === 1 ? CYAN : WHITE, THEME.dk1, t);
    if (i < 4) fleche(x + 1.62, 2.39, x + 2.94, 2.39, CYAN, 2.5);
    milieu(t, x, 2.86, 2.16, .38, { fontSize: 17, bold: true, align: "center" }); texte(d, x, 3.27, 2.16, .8, { fontSize: 14, color: PALE, align: "center" });
  }
  entete("Un message : six champs", .55, 4.24, 4.6); carte(.55, 4.66, 4.6, 1.96, "Message", WHITE); carte(.55, 4.66, 4.6, .02, "Séparation", SOFT);
  const ex = [["event_id", "029096de…"], ["sensor_id", "R3-S02"], ["room_id", "R3"], ["event_ts", "26 déc., 23:17:21 UTC"], ["temperature", "5,8 °C"], ["humidity", "97,7 %"]];
  ex.forEach(([k, v], i) => { milieu(k, .75, 4.77 + i * .295, 1.5, .28, { fontSize: 14, color: BAND }); milieu(v, 2.35, 4.77 + i * .295, 2.7, .28, { fontSize: 14, bold: true, color: NAVY }); });
  panneau("Cinq requêtes Spark, lancées en même temps", 5.4, 4.24, 7.2, 2.38);
  [["sensor_minutes", "moyenne par capteur, chaque minute"], ["room_windows", "moyenne par chambre, sur 5 minutes"], ["monitor", "décide s'il y a un problème, et lequel"], ["dlq", "met de côté les messages refusés"], ["lake", "archive tout en fichiers Parquet"]].forEach(([k, v], i) => {
    milieu(k, 5.6, 4.76 + i * .355, 1.9, .34, { bold: true, color: i === 2 ? CYAN : WHITE }); milieu(v, 7.6, 4.76 + i * .355, 4.9, .34); });

  // ---------- 5. question 1 ----------
  page("CONTENU", "Quand un résultat est-il définitif ?");
  const X = (m) => .95 + (m + 12) * 11.1 / 12.6;
  panneau("Quelles mesures sont encore acceptées ?", .55, 1.42, 12.05, 2.42);
  carte(X(-12), 2.52, X(-2) - X(-12), .5, "Trop tard", NAVY); carte(X(-2), 2.52, X(0) - X(-2), .5, "Accepté", CYAN);
  milieu("trop tard : écartée et comptée", X(-9), 2.52, X(-2) - X(-9), .5, { fontSize: 16, align: "center" }); milieu("acceptée", X(-2), 2.52, X(0) - X(-2), .5, { fontSize: 16, bold: true, color: NAVY, align: "center" });
  s.addShape(O, { x: X(-10) - .13, y: 2.64, w: .26, h: .26, fill: { color: RED }, objectName: "Mesure en retard" });
  milieu("mesure en retard de 10 min", X(-10) - 1.3, 2.06, 2.6, .36, { align: "center" }); milieu("watermark", X(-2) - .9, 2.06, 1.8, .36, { bold: true, color: CYAN, align: "center" }); milieu("dernière mesure", X(0) - 1, 2.06, 2, .36, { align: "center" });
  [-12, -10, -8, -6, -4, -2, 0].forEach((m) => { fleche(X(m), 3.02, X(m), 3.14, SOFT, 1, { endArrowType: "none" }); milieu(m ? `−${-m} min` : "0", X(m) - (m === -12 ? .3 : .6), 3.2, 1.2, .34, { fontSize: 14, color: PALE, align: m === -12 ? "left" : "center" }); });
  carte(.55, 4.04, 5.9, .78, "Règle", WHITE);
  milieu([nav("watermark  =  dernière mesure  −  "), nav("2 min", { bold: true })], .6, 4.04, 5.8, .78, { fontSize: 20, align: "center" });
  for (const [i, [Ic, t, d]] of [[Fa.FaDesktop, "À l'écran : ", "affiché tout de suite, puis corrigé (mode update)"], [Fa.FaGavel, "Les décisions : ", "une fois la minute fermée (mode append)"]].entries()) {
    const y = 4.98 + i * .88; carte(.55, y, 5.9, .76, t); await rond(Ic, .7, y + .13, .5); milieu([fort(t), r(d)], 1.38, y, 4.95, .76, { fontSize: 14 }); }
  panneau("Le piège : une seule horloge en avance", 6.7, 4.04, 5.9, 2.58);
  await figure("message_refuse.png", 6.9, 4.6, 5.5, 1.08, "Message refusé dans Kafka, avec sa position d'origine et la raison : event_ts in the future, wrong clock");
  texte([fort("Avant : "), r("12 000 mesures jetées à cause d'une date du lendemain. "), fort("Maintenant : "), r("ce message est refusé, avec la raison.")], 6.9, 5.8, 5.5, .75, { fontSize: 14 });
  credit("Figure : interface de Kafka, séance du 27 décembre");

  // ---------- 6. question 2 ----------
  page("CONTENU", "Quelle taille ? La mémoire reste plate");
  const Q = csv("requete_monitor.csv").map((q) => ({ t: Date.parse(q.ts.replace(" ", "T").replace("+00", "Z")) / 60000, lu: +q.num_input_rows, etat: +q.state_rows }));
  const t0 = Q[0].t; let cum = 0; Q.forEach((q) => { q.t -= t0; cum += q.lu; q.cum = cum; });
  if (cum < 676500 || cum > 677500) throw new Error("mesures lues : " + cum);
  const grille = [], lus = [], etats = []; let k6 = 0;                          // un point toutes les 10 s, dernière valeur connue
  for (let t = 0; t <= Q[Q.length - 1].t + 1e-6; t += 1 / 6) { while (k6 + 1 < Q.length && Q[k6 + 1].t <= t + 1e-9) k6++; grille.push(`${Math.round(t)} min`); lus.push(Q[k6].cum); etats.push(Q[k6].etat); }
  const pause = Q.slice(1).map((q, i) => [Q[i].t, q.t]).filter(([a, b]) => b - a > .5 && a > 1.05);
  if (pause.length !== 1) throw new Error("arrêts : " + JSON.stringify(pause));
  panneau("Requête des décisions : 34 minutes de séance", .55, 1.42, 7.45, 4.3);
  legende([["Mesures lues depuis le début", SOFT, 2.6], ["Lignes gardées en mémoire", CYAN, 2.4]], .85, 1.93);
  { const cx = .65, cw = 7.25, cy = 2.25, ch = 3.4, L6 = { x: .13, y: .04, w: .85, h: .82 }, px = (t) => cx + cw * (L6.x + L6.w * t / ((grille.length - 1) / 6));
    s.addShape(R, { x: px(pause[0][0]), y: cy + ch * L6.y, w: px(pause[0][1]) - px(pause[0][0]), h: ch * L6.h, fill: { color: RED, transparency: 35 }, objectName: "Spark arrêté" });
    courbes([{ name: "Mesures lues", labels: grille, values: lus }, { name: "Lignes en mémoire", labels: grille, values: etats }], cx, cy, cw, ch, [HEX.soft, HEX.cyan], "Les mesures lues montent jusqu'à 677 000 ; les lignes en mémoire restent près de 1 700", { valAxisMinVal: 0, valAxisMaxVal: 800000, valAxisMajorUnit: 200000, valAxisLabelFormatCode: "# ##0", catAxisLabelFrequency: 60, lineSize: 3, layout: L6 });
    milieu("Spark arrêté", px(pause[0][1]) + .1, 4.25, 1.4, .34, { fontSize: 14 }); }
  panneau("Ce que Spark garde en mémoire", 8.25, 1.42, 4.35, 2.55);
  for (const [i, [Ic, t]] of [[Fa.FaFingerprint, "Les identifiants récents, pour les doublons"], [Fa.FaHourglassHalf, "Les minutes encore ouvertes"], [Fa.FaWarehouse, "Une journée de minutes par chambre (15\u00a0ko)"]].entries()) await ligneIcone(Ic, t, 8.42, 1.97 + i * .65, 4.05, .6);
  carte(8.25, 4.17, 4.35, 1.55, "Chiffres");
  [["677 000", "mesures lues", WHITE], ["1 700", "lignes en mémoire", CYAN]].forEach(([v, t, c], i) => { milieu(v, 8.35 + i * 2.1, 4.3, 2.05, .72, { fontSize: 28, bold: true, color: c, align: "center" }); milieu(t, 8.35 + i * 2.1, 5.02, 2.05, .4, { fontSize: 14, align: "center" }); });
  bandeau([fort("Ce qui limite la mémoire : "), r("le watermark, qui dit à Spark ce qu'il peut oublier")]);
  credit("Au départ, 54 900 lignes : 30 h d'historique relues d'un coup");

  // ---------- 7. question 3 : le même dessin trois fois ----------
  page("CONTENU", "Et si Spark est tué en plein travail ?");
  const scene = (x0, t, { pile, arret, gros, v, d }) => {
    panneau(t, x0, 1.42, 3.88, 3.1);
    [["Kafka", .15], ["Spark", 1.465], ["Base", 2.78]].forEach(([n, dx]) => milieu(n, x0 + dx, 2.58, .95, .56, { fill: { color: n === "Spark" && arret ? RED : n === "Spark" ? CYAN : WHITE }, color: n === "Spark" && arret ? WHITE : NAVY, bold: true, fontSize: 16, align: "center", objectName: n }));
    for (let i = 0; i < pile; i++) s.addShape(R, { x: x0 + .15 + (i % 6) * .164, y: 2.38 - Math.floor(i / 6) * .165, w: .13, h: .13, fill: { color: arret || gros ? CYAN : SOFT }, objectName: "Mesures en attente" });
    if (!arret) { fleche(x0 + 1.13, 2.86, x0 + 1.435, 2.86, gros ? CYAN : WHITE, gros ? 3 : 1.75); fleche(x0 + 2.445, 2.86, x0 + 2.75, 2.86, gros ? CYAN : WHITE, gros ? 3 : 1.75); }
    milieu(v, x0 + .15, 3.28, 3.58, .6, { fontSize: 28, bold: true, align: "center", color: arret ? WHITE : CYAN }); milieu(d, x0 + .15, 3.88, 3.58, .5, { fontSize: 14, align: "center" });
  };
  scene(.55, "Avant", { pile: 2, v: "environ 600", d: "mesures lues toutes les 5 s" });
  scene(4.63, "Pendant une minute : Spark est tué", { pile: 18, arret: true, v: "0", d: "mesure lue, mais Kafka garde tout" });
  scene(8.72, "Après : Spark est relancé", { pile: 2, gros: true, v: "9 607", d: "mesures rattrapées en un lot de 11 s" });
  for (const [i, [Ic, t, d]] of [[Fa.FaStream, "Kafka", "garde les mesures en attente"], [Fa.FaBookmark, "Le checkpoint", "note où reprendre le travail"], [Fa.FaFingerprint, "L'identifiant", "écarte un message reçu deux fois"], [Fa.FaPen, "L'écriture", "remplace la ligne au lieu d'en ajouter"]].entries()) {
    const x = .55 + i * 3.05; carte(x, 4.72, 2.9, .98, t); await rond(Ic, x + .15, 4.96, .5);
    milieu(t, x + .78, 4.78, 2.05, .32, { fontSize: 16, bold: true }); texte(d, x + .78, 5.12, 2.05, .54, { fontSize: 14, color: PALE });
  }
  bandeau([fort("Résultat : "), r("un lot peut être refait, il n'est compté qu'une seule fois")]);
  credit("Séance du 27 décembre. Les petits carrés sont une illustration");

  // ---------- 8. les règles ----------
  page("CONTENU", "Reconnaître la cause, pas seulement le chaud");
  const ouv = JSON.parse(DATA("ouverture.json")), mn = ouv.t.map((m) => `${m} min`.replace("-", "−"));
  panneau("Une vraie porte ouverte pendant 30 minutes", .55, 1.42, 6.6, 5.2);
  const L8 = { x: .13, y: .05, w: .79, h: .78 }, cx8 = .65, cw8 = 6.4, px8 = (m) => cx8 + cw8 * (L8.x + L8.w * (m + 30) / 90);
  [["Humidité", ouv.hum, 60, 100, 20, '0" %"', HEX.cyan, 2.27, 60], ["Température", ouv.temp, 4, 12, 4, '0" °C"', "FFFFFF", 4.65, 30]].forEach(([n, v, a, b, u, f, c, y]) => {
    const h = 1.9; s.addShape(R, { x: px8(0), y: y + h * L8.y, w: px8(30) - px8(0), h: h * L8.h, fill: { color: SOFT, transparency: 70 }, objectName: "Porte ouverte" });
    milieu([r(n, { bold: true, color: n === "Humidité" ? CYAN : WHITE })], .85, y - .37, 3, .35, { fontSize: 16 });
    milieu("porte ouverte", px8(0), y - .37, px8(30) - px8(0), .35, { fontSize: 14, color: PALE, align: "center" });
    courbes([{ name: n, labels: mn, values: v }], cx8, y, cw8, h, [c], n === "Humidité" ? "L'humidité atteint 100 % en quelques minutes" : "La température monte lentement, de 6,5 à 10 °C", { valAxisMinVal: a, valAxisMaxVal: b, valAxisMajorUnit: u, valAxisLabelFormatCode: f, catAxisLabelFrequency: 30, layout: L8 });
  });
  for (const [i, [Ic, t, d]] of [[Fa.FaDoorOpen, "Porte ouverte", "L'humidité saute. Un petit modèle, appris sur 56 vraies ouvertures, reconnaît ce saut."], [Fa.FaFan, "Panne de froid", "Plus chaud que d'habitude à ce moment du dégivrage, et ça monte pendant 40\u00a0min."], [Fa.FaThermometerHalf, "Capteur en défaut", "Muet, bloqué ou trop loin des autres : mis de côté, la chambre reste surveillée."]].entries()) {
    const y = 1.42 + i * 1.3; carte(7.4, y, 5.2, 1.15, t); await rond(Ic, 7.55, y + .25, .65); texte(t, 8.42, y + .1, 4.05, .34, { fontSize: 17, bold: true }); texte(d, 8.42, y + .44, 4.08, .68, { fontSize: 14, color: PALE });
  }
  carte(7.4, 5.32, 5.2, 1.3, "36 sur 42"); milieu("36 / 42", 7.55, 5.32, 1.85, 1.3, { fontSize: 28, bold: true, color: CYAN });
  milieu("vraies ouvertures de 10 min ou plus vues par le modèle, en 4 min, sur des jours jamais appris", 9.45, 5.32, 3.05, 1.3, { fontSize: 14 });
  credit("Mesures : Henrichs, Stoll et Krupitzer, univ. de Hohenheim, CC BY 4.0");

  // ---------- 9. une panne, minute par minute ----------
  page("CONTENU", "Une panne de froid annoncée 2 h 52 à l'avance");
  const P = csv("panne_froid.csv").filter((q) => q.minute >= "2026-12-27 02:06").slice(0, 301), idx = (h) => P.findIndex((q) => q.minute.slice(11, 16) === h);
  const porte = [idx("02:56"), idx("03:04")], ann = idx("03:08"), hors = P.findIndex((q) => +q.temp > 8);
  if (hors - ann !== 172 || ann !== 62 || porte[1] - porte[0] !== 8) throw new Error(`repères : ${hors} ${ann} ${porte}`);
  const hh = P.map((_, i) => `${i / 60} h`);
  panneau("Chambre des légumes : température depuis la coupure du froid", .55, 1.42, 12.05, 3.62);
  legende([["Température mesurée", CYAN, 1.9], ["D'habitude, au même moment", SOFT, 2.5], ["Limite : 8 °C", RED, 1.2]], .85, 1.92);
  { const cx = .65, cw = 11.85, cy = 2.25, ch = 2.72, L9 = { x: .065, y: .04, w: .92, h: .67 }, px = (i) => cx + cw * (L9.x + L9.w * i / 300);
    courbes([{ name: "Température mesurée", labels: hh, values: P.map((q) => +q.temp) }, { name: "D'habitude", labels: hh, values: P.map((q) => +q.normal_temp) }, { name: "Limite", labels: hh, values: P.map(() => 8) }], cx, cy, cw, ch, [HEX.cyan, HEX.soft, HEX.red], "La température monte de 5 à plus de 8 °C en quatre heures, pendant que l'habitude reste près de 5 °C", { valAxisMinVal: 4, valAxisMaxVal: 10, valAxisMajorUnit: 2, valAxisLabelFormatCode: '0" °C"', catAxisLabelFrequency: 60, layout: L9 });
    const yb = cy + ch * (L9.y + L9.h) + .41;
    [[0, porte[0], NAVY, WHITE, "rien de signalé"], [porte[0], ann, WHITE, NAVY, ""], [ann, hors, CYAN, NAVY, "panne de froid annoncée, chambre encore dans sa limite"], [hors, 300, RED, WHITE, "hors limite"]].forEach(([a, b, f, c, t]) => milieu(t || " ", px(a), yb, px(b) - px(a), .34, { fill: { color: f }, color: c, fontSize: 14, align: "center", objectName: t || "Porte annoncée à tort" })); }
  chiffre("1 h 02", "pour annoncer la panne, à 6,3 °C au lieu de 5,1 °C d'habitude", .55, 5.2, 3.88, 1.42);
  chiffre("2 h 52", "entre l'annonce et la limite, pour déplacer les produits", 4.63, 5.2, 3.88, 1.42);
  chiffre("40 min", "de hausse observée avant l'annonce, pour ne pas sonner pour rien", 8.72, 5.2, 3.88, 1.42);
  credit("Séance simulée du 27 décembre. En blanc : 8 min signalées « porte ouverte »");

  // ---------- 10. comparaison ----------
  page("CONTENU", "Prévenir tôt, sans sonner pour rien");
  const met = ["Première version", "CUSUM", "Limite franchie", "Coldchain"], cm = [HEX.soft, HEX.soft, HEX.soft, HEX.cyan];
  panneau("Fausses alertes par chambre et par jour", .55, 1.42, 5.9, 3.5);
  barres([{ name: "Fausses alertes", labels: met, values: [2.413, 1.34, .24, .34] }], .65, 1.9, 5.7, 2.5, cm, "Fausses alertes par chambre et par jour : 2,41 ; 1,34 ; 0,24 ; 0,34", { dataLabelFormatCode: "0.00", valAxisMaxVal: 2.8, dataLabelFontSize: 17 });
  panneau("Panne de froid : délai médian (min) et pannes vues", 6.7, 1.42, 5.9, 3.5);
  barres([{ name: "Délai", labels: met, values: [98, 53, 130, 57] }], 6.8, 1.9, 5.7, 2.5, cm, "Délai médian pour voir une panne de froid : 98, 53, 130 et 57 minutes", { dataLabelFormatCode: "0", valAxisMaxVal: 155, dataLabelFontSize: 17 });
  ["36 / 40", "40 / 40", "32 / 40", "39 / 40"].forEach((v, i) => milieu(v, 6.95 + i * 1.36, 4.42, 1.36, .36, { fontSize: 14, align: "center", bold: true, color: i === 3 ? CYAN : PALE }));
  milieu("comptées sur 150 journées simulées sans panne", .75, 4.42, 5.5, .36, { fontSize: 14, align: "center", color: PALE });
  for (const [i, [Ic, t, d]] of [[Fa.FaBalanceScale, "Ce que nous avons gagné", "Sept fois moins de fausses alertes que la première version, et une panne de froid vue 41 min plus tôt."], [Fa.FaClock, "Prévenu à temps ?", "85 pannes de froid simulées sur 100 sont annoncées avant la limite."]].entries()) {
    const x = .55 + i * 6.15; carte(x, 5.12, 5.9, 1.5, t); await rond(Ic, x + .2, 5.47, .8); milieu(t, x + 1.25, 5.2, 4.5, .4, { fontSize: 17, bold: true, color: CYAN }); texte(d, x + 1.25, 5.62, 4.5, .92, { fontSize: 15 }); }
  credit("Vues : en moins de 6 h. CUSUM : méthode classique, additionne les petits écarts");

  // ---------- 11. démo ----------
  page("CONTENU", "Démo : ouvrir une porte, puis tuer Spark");
  for (const [i, [t, f, alt]] of [["Après 30 secondes environ : 4,5 °C", "ecran_warning.png", "Tableau de bord : Dairy passe en WARNING, consigne « Close the door »"], ["Après 1 min 10 environ : 7,9 °C", "ecran_alert.png", "Tableau de bord : Dairy passe en ALERT, consigne « Close the door »"]].entries()) {
    const y = 1.42 + i * 2.23; entete(t, .55, y, 5.25); carte(.55, y + .42, 5.25, .02, "Séparation", SOFT); await (async () => { carte(.55, y + .44, 5.25, 1.62, "Cadre blanc", WHITE); await ajuster(FIG(f), .63, y + .48, 5.09, 1.54, alt); })(); }
  panneau("Ce que je fais, et ce qu'il faut regarder", 6.05, 1.42, 6.55, 4.29);
  [["J'ouvre la porte des produits laitiers", "inject door_open : l'écran dit « fermer la porte »"], ["J'envoie des doublons et une mesure en retard", "le compteur des mesures trop tardives prend 1"], ["Je tue Spark, puis je le relance", "les courbes se figent, puis se complètent"], ["Je lance la vérification", "verify : attendu, 0 décision différente"]].forEach(([a, b], i) => {
    const y = 2.02 + i * .92; milieu(String(i + 1), 6.25, y + .06, .5, .5, { shape: O, fill: { color: i === 2 ? RED : CYAN }, color: i === 2 ? WHITE : NAVY, bold: true, fontSize: 17, align: "center" });
    milieu(a, 7, y - .02, 5.45, .36, { fontSize: 17, bold: true }); milieu(b, 7, y + .35, 5.45, .34, { fontSize: 14, color: PALE }); });
  bandeau([fort("Horloge × 30 : "), r("une demi-heure de porte ouverte dure une minute")]);
  credit("Figures : tableau de bord Grafana, séance du 27 décembre");

  // ---------- 12. preuve ----------
  page("CONTENU", "Vérifier : tout recalculer sans Spark");
  panneau("Deux chemins, puis une comparaison", .55, 1.42, 6.3, 3.3);
  const bloc = (t, x, y, w, f, c = NAVY) => milieu(t, x, y, w, .72, { fill: { color: f }, color: c, bold: true, fontSize: 16, align: "center" });
  bloc("Kafka", .75, 2.92, 1.15, WHITE); bloc("Spark, puis la base", 2.4, 2.1, 2.25, SOFT); bloc("Recalcul sans Spark", 2.4, 3.74, 2.25, CYAN); bloc("Pareil ?", 5.3, 2.92, 1.35, WHITE);
  fleche(1.95, 3.1, 2.36, 2.5, WHITE, 2); fleche(1.95, 3.46, 2.36, 4.06, CYAN, 2); fleche(4.69, 2.5, 5.26, 3.1, WHITE, 2); fleche(4.69, 4.06, 5.26, 3.46, CYAN, 2);
  panneau("Ce qui est identique", 7.1, 1.42, 5.5, 3.3);
  [["Démo du 27 décembre", "53 260 / 53 261", "29 / 29"], ["Vraie chambre", "51 459 / 51 459", "56 / 56"]].forEach(([t, a, b], i) => { const y = 1.95 + i * 1.38;
    texte(t, 7.3, y, 5.1, .32, { bold: true, fontSize: 16 }); milieu(a, 7.3, y + .32, 3.2, .55, { fontSize: 26, bold: true, color: CYAN }); milieu(b, 10.6, y + .32, 1.9, .55, { fontSize: 26, bold: true, color: CYAN }); milieu("moyennes d'une minute", 7.3, y + .86, 3.2, .32, { fontSize: 14, color: PALE }); milieu("incidents", 10.6, y + .86, 1.9, .32, { fontSize: 14, color: PALE }); });
  for (const [i, [Ic, f, c, t, d]] of [[Fa.FaCheck, GREEN, THEME.dk1, "La seule différence est voulue", "Une mesure envoyée exprès avec 10 minutes de retard : Spark l'a écartée, comme prévu."], [Fa.FaShieldAlt, CYAN, THEME.dk1, "Malgré les pannes provoquées", "Spark tué, messages en double : rien n'est perdu, rien n'est compté deux fois."]].entries()) {
    const x = .55 + i * 6.15; carte(x, 4.95, 5.9, 1.67, t); await rond(Ic, x + .2, 5.38, .8, f, c, t); milieu(t, x + 1.25, 5.07, 4.5, .42, { fontSize: 17, bold: true }); texte(d, x + 1.25, 5.52, 4.5, 1, { fontSize: 15 }); }
  credit("Les deux séances ont été vérifiées avec la commande verify");

  // ---------- 13. conclusion ----------
  page("CONTENU", "Ce qu'il faut retenir");
  for (const [i, [Ic, t, d]] of [[Fa.FaClock, "Quand est-ce définitif ?", "Après deux minutes. Ensuite, une décision ne change plus."], [Fa.FaMemory, "Quelle taille ?", "Environ 1 700 lignes en mémoire, même après 677 000 mesures."], [Fa.FaRedo, "Et si ça tourne deux fois ?", "Le résultat est le même : un arrêt brutal ne change aucune décision."], [Fa.FaBell, "Et pour l'opérateur ?", "Une alerte qui nomme la cause et dit quoi faire en premier."]].entries()) {
    const y = 1.42 + i * 1.33; carte(.55, y, 7.95, 1.21, t); await rond(Ic, .75, y + .205, .8, i === 3 ? GREEN : WHITE, THEME.dk1, t);
    milieu(t, 1.85, y + .12, 6.5, .45, { fontSize: 20, bold: true, color: CYAN }); milieu(d, 1.85, y + .6, 6.5, .45, { fontSize: 16 }); }
  await photo("photo_vaccins.jpg", 8.75, 1.42, 3.85, 2.75, 15, "Des caisses de vaccins dans une chambre froide");
  carte(8.75, 4.17, 3.85, 2.45, "Merci"); milieu([r("Merci !", { breakLine: true, fontSize: 40, bold: true }), r("Vos questions ?", { fontSize: 22, color: CYAN })], 8.85, 4.3, 3.65, 2.2, { align: "center" });
  credit("Photo : Governo do Estado de São Paulo, Wikimedia Commons, CC BY 2.0");

  // ---------- 14. secours ----------
  page("CONTENU", "Secours : la démo filmée");
  s.addMedia({ type: "video", path: IMG("demo_secours.mp4"), x: 0, y: 0, w: 13.333, h: 7.5, cover: "image/png;base64," + fs.readFileSync(IMG("demo_secours.png")).toString("base64"), objectName: "Démo filmée" });

  // ---------- écriture, puis couleurs et police du thème ----------
  await pres.writeFile({ fileName: OUT });
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  for (const f of Object.keys(zip.files).filter((n) => /theme\/theme\d+\.xml$/.test(n))) {
    let t = await zip.file(f).async("string");
    for (const [k, v] of Object.entries(THEME)) t = t.replace(new RegExp(`<a:${k}>.*?</a:${k}>`, "s"), `<a:${k}><a:srgbClr val="${v}"/></a:${k}>`);
    zip.file(f, t.replace(/<a:latin typeface="[^"]*"/g, `<a:latin typeface="${FONT}"`));
  }
  for (const n of Object.keys(zip.files).filter((n) => /slides\/slide\d+\.xml$/.test(n)))    // texte alternatif de la vidéo, que pptxgenjs n'écrit pas
    zip.file(n, (await zip.file(n).async("string")).replace(/name="Démo filmée"( descr="[^"]*")?/, 'name="Démo filmée" descr="Enregistrement muet de l’écran pendant la démo"'));
  for (const n of Object.keys(zip.files).filter((n) => /charts\/chart\d+\.xml$/.test(n)))   // pas de graduations : elles se touchent sur les longues courbes
    zip.file(n, (await zip.file(n).async("string")).replace(/<c:majorTickMark val="[^"]*"/g, '<c:majorTickMark val="none"'));
  fs.writeFileSync(OUT, await zip.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("ok", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
