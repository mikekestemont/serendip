#!/usr/bin/env python3
"""Build data/authorities/works.csv — the hand-curated Munk Olsen work ->
Trismegistos authorwork crosswalk.

The real works were identified by hand from the incipit index (the noisy
`work_tags` keys include apparatus sigla, catalogue headers and OCR debris,
which are excluded here). Each work carries a clean Latin title, the set of
`work_tags` keys that denote it (aliases), and — where a confident Latin-title
match exists within the author's Trismegistos works — a TM authorwork id.
Pseudepigrapha and commentaries carry their own TM author id (tm_author).
A work with no confident match gets no work-level link (the page falls back to
the author-level TM page).

TM title / date-range / genre are looked up ONCE from the Hades export and
baked into the CSV, so the committed crosswalk is self-contained and the build
pipeline never needs the (uncommitted) Hades export. The lookup is by
authorwork id, and the TM author of a work is the one TM files it under.

TM's own review (data/authorities/tm_review.csv, one row per verdict) is
applied on top of the curation below: an authorwork id TM supplied or corrected
replaces ours. An id newer than the Hades export keeps an empty TM author and
title (pending TM's next export) rather than borrowing the chapter's author.

Run from pipeline/:  python3 -I build_works_crosswalk.py
"""
import csv, os

HADES = "/Users/mikekestemont/GitRepos/hades/data/export_2026/authorwork.csv"
HERE = os.path.dirname(os.path.abspath(__file__))
AUTH = os.path.join(HERE, "..", "data", "authorities")

# author abbr -> TM author id (principal author of the chapter)
TM_AUTHOR = {}
for r in csv.DictReader(open(os.path.join(AUTH, "tm_authors.csv"))):
    if r.get("abbr") and r.get("tm_id", "").strip():
        TM_AUTHOR[r["abbr"].strip()] = r["tm_id"].strip()

# Curation: author -> list of (key, title, [aliases], tm_work_id, tm_author_or_None)
# tm_work_id "" = no confident work-level match (author-level fallback).
# tm_author None = the chapter's own author; set it for works TM files under a
# different author (pseudepigrapha, commentaries).
CUR = {
 "Apic.": [
   ("de re coquin.", "De re coquinaria", [], "5977", None),
   ("exc. Vin.", "Excerpta a Vinidario", [], "", None),
 ],
 "Apul.": [
   ("herm.", "Peri hermeneias", [], "", None),
   ("Socr.", "De deo Socratis", [], "5511", None),
   ("Plat.", "De Platone et eius dogmate", [], "5512", None),
   ("mund.", "De mundo", [], "11290", None),
   ("Ascl.", "Asclepius (Ps.-Apuleius)", ["Asci."], "", None),
   ("herb.", "Herbarius (De herbarum medicaminibus)", [], "", None),
   ("sphaer.", "Ratio sphaerae", [], "", None),
   ("apol.", "Apologia", [], "5509", None),
   ("met.", "Metamorphoseon libri XI", [], "5514", None),
   ("flor.", "Florida", [], "5513", None),
   ("de fato", "De fato", [], "", None),
   ("de abla", "Liber de ablatione (De simplicibus)", [], "", None),
   ("rem. salut.", "De remediis salutaribus", [], "", None),
 ],
 "Caes.": [
   ("Gall.", "De bello Gallico", ["Rail.", "Grail.", "Call."], "4494", None),
   ("ciu.", "De bello ciuili", [], "91", None),
   ("Alex.", "De bello Alexandrino", [], "", None),
   ("Afr.", "De bello Africano", [], "", None),
   ("Hisp.", "De bello Hispaniensi", [], "", None),
   ("cosmogr.", "Cosmographia Iulii Caesaris", [], "", None),
 ],
 "Calp. Flacc.": [
   ("declam.", "Declamationes", ["dedam."], "6338", None),
 ],
 "Calp. Sic.": [
   ("ecl.", "Eclogae", [], "5859", None),
   ("Nemes. ecl.", "Eclogae (attrib. Nemesianus)", [], "", None),
 ],
 "Cato": [
   ("sentent.", "Sententiae (Dicta Catonis)", [], "", None),
   ("orig.", "Origines", [], "5566", None),
   ("agr.", "De agricultura", [], "5860", None),
 ],
 # TM's review (tm_review.csv, 2026-12-08) gives the chapter author 1933,
 # Pseudo-Marcus Porcius Cato, instead of Dionysius Cato (174). TM's October
 # export still files 2486 under 174; on 2026-12-10 TM explained that 174 is
 # merged into 1933 and 21121 'Catonis disticha' into 2486, so 2486 stays.
 "Cato Min.": [
   ("dist.", "Disticha Catonis", [], "2486", "1933"),
   ("prol.", "Prologus (Epistula)", [], "2486", "1933"),
   ("breu. sent.", "Breues sententiae", [], "2486", None),
   ("monost.", "Monosticha", [], "", None),
 ],
 "Catull.": [
   ("carm.", "Carmina", [], "2227", None),
 ],
 "Cels.": [
   ("med.", "De medicina", [], "5369", None),
   ("prohoem.", "Prohoemium", [], "", None),
   ("epist. Calist.", "Epistula ad C. Iulium Callistum", [], "", None),
 ],
 "Cens.": [
   ("de die natali", "De die natali", [], "95", None),
   ("Fragmenta", "Fragmenta (De accentibus)", [], "", None),
 ],
 "Cic.": [
   ("inu.", "De inuentione", [], "5577", None),
   ("rhet. Her.", "Rhetorica ad Herennium", [], "5986", "7379"),
   ("somn.", "Somnium Scipionis", [], "5597", None),
   ("Macr. somn.", "Commentarii in Somnium Scipionis (Macrobius)", [], "506", "540"),
   ("fin.", "De finibus bonorum et malorum", [], "5575", None),
   ("top.", "Topica", [], "5600", None),
   ("Lael.", "Laelius de amicitia", [], "5568", None),
   ("Cato", "Cato maior de senectute", [], "5595", None),
   ("off.", "De officiis", [], "109", None),
   ("Arat.", "Aratea", ["Arat. exc."], "6061", None),
   ("part.", "Partitiones oratoriae", [], "5587", None),
   ("synon.", "Synonyma (Ps.-Cicero)", [], "", None),
   ("parad.", "Paradoxa Stoicorum", [], "6063", None),
   ("diff.", "Differentiae (Ps.-Cicero)", [], "", None),
   ("Phil.", "In M. Antonium orationes Philippicae", [], "110", None),
   ("Catil.", "In L. Catilinam orationes", ["Catii."], "668", None),
   ("Tim.", "Timaeus", [], "6065", None),
   ("in Sall.", "In Sallustium inuectiua", ["in Sali.", "in Sail."], "19416", None),
   ("orat.", "Orator", [], "5586", None),
   ("nat. deor.", "De natura deorum", [], "5585", None),
   ("diu.", "De diuinatione", [], "5573", None),
   ("Marcell.", "Pro M. Marcello", [], "5582", None),
   ("Lig.", "Pro Q. Ligario", [], "5581", None),
   ("prou.", "De prouinciis consularibus", [], "5589", None),
   ("Deiot.", "Pro rege Deiotaro", [], "5571", None),
   ("de orat.", "De oratore", [], "5572", None),
   ("Sest.", "Pro P. Sestio", [], "5596", None),
   ("fat.", "De fato", [], "5574", None),
   ("fam.", "Epistulae ad familiares", [], "108", None),
   ("har. resp.", "De haruspicum responsis", [], "5576", None),
   ("Balb.", "Pro L. Balbo", [], "5569", None),
   ("p. red. in sen.", "Post reditum in senatu", [], "5594", None),
   ("p. red. ad Quir.", "Post reditum ad Quirites", [], "5593", None),
   ("Cael.", "Pro M. Caelio", [], "112", None),
   ("dom.", "De domo sua", [], "459", None),
   ("leg.", "De legibus", [], "5578", None),
   ("Tusc.", "Tusculanae disputationes", ["Tuse."], "442", None),
   ("ac.", "Academica", ["ac. I", "ac. II"], "101", None),
   ("opt. gen.", "De optimo genere oratorum", [], "6062", None),
   ("Arch.", "Pro A. Licinio Archia", [], "111", None),
   ("Mil.", "Pro T. Annio Milone", [], "5583", None),
   ("exil.", "Oratio pridie quam in exilium iret (spuria)", ["exii."], "", None),
   ("epist. ad Oct.", "Epistula ad Octauianum (spuria)", [], "", None),
   ("Manil.", "Pro lege Manilia (De imperio Cn. Pompei)", ["Manii."], "1429", None),
   ("Caecin.", "Pro A. Caecina", [], "1590", None),
   ("Cluent.", "Pro A. Cluentio Habito", [], "1461", None),
   ("Font.", "Pro M. Fonteio", [], "1096", None),
   ("Planc.", "Pro Cn. Plancio", ["Plane."], "669", None),
   ("Sull.", "Pro P. Sulla", [], "5598", None),
   ("Flacc.", "Pro L. Valerio Flacco", [], "1534", None),
   ("Verr.", "In Verrem", ["Verr. II", "Yerr. II", "Yerr."], "1506", None),
   ("leg. agr.", "De lege agraria", [], "5579", None),
   ("Q. Cic. pet.", "Commentariolum petitionis (Q. Cicero)", [], "", None),
   ("Vatin.", "In P. Vatinium testem interrogatio", ["Yatin."], "5601", None),
   ("Brut.", "Brutus", [], "440", None),
   ("diu. in Caec.", "Diuinatio in Q. Caecilium", [], "670", None),
 ],
 "Colum.": [
   ("de re rust.", "De re rustica", [], "471", None),
 ],
 "Curt.": [
   ("hist. Alex.", "Historiae Alexandri Magni", ["Mst. Alex."], "124", None),
 ],
 "Dares": [
   ("exc. Troiae", "De excidio Troiae historia", [], "2737", None),
   ("epist.", "Epistula (Ps.-Cornelius Nepos)", [], "", None),
 ],
 "Dict.": [
   ("ephem.", "Ephemeris belli Troiani", [], "5281", None),
   ("prol.", "Prologus / Epistula", [], "", None),
 ],
 "Flor.": [
   ("epit.", "Epitoma de Tito Liuio (Historia Romana)", [], "158", None),
   ("Verg.", "Vergilius orator an poeta", [], "5997", None),
 ],
 "Frontin.": [
   ("strat.", "Strategemata", [], "160", None),
   ("aq.", "De aquae ductu urbis Romae", [], "5618", None),
 ],
 "Gell.": [
   ("noct. Att.", "Noctes Atticae", [], "484", None),
 ],
 "Germ.": [
   ("phaen.", "Aratea (Phaenomena)", [], "5622", None),
   ("fragm.", "Fragmenta", ["îragm."], "", None),
 ],
 "Gratt.": [
   ("cyneg.", "Cynegetica", [], "2668", None),
 ],
 "Homer.": [
   ("Ilias", "Ilias Latina", ["Dias", "Hias", "Bias", "Rias"], "5982", None),
 ],
 "Hor.": [
   ("carm.", "Carmina", [], "5637", None),
   ("sat.", "Sermones (Satirae)", [], "5641", None),
   ("epist.", "Epistulae", [], "5639", None),
   ("ars", "Ars poetica (Epistula ad Pisones)", [], "5636", None),
   ("epod.", "Epodon liber", [], "5640", None),
   ("carm. saec.", "Carmen saeculare", [], "5638", None),
 ],
 "Hyg.": [
   ("astr.", "De astronomia", [], "582", None),
 ],
 "Iustin.": [
   ("epit.", "Epitoma Historiarum Philippicarum", [], "218", None),
   ("praef.", "Praefatio", [], "", None),
   ("Pomp. Trog. prol.", "Prologi (Pompeius Trogus)", ["Trog. Pomp. prol."], "", None),
 ],
 "Iuv.": [
   ("sat.", "Saturae", [], "524", None),
 ],
 # ---- Tome II ----
 "Liv.": [
   ("hist.", "Ab urbe condita", [], "236", None),
   ("perioch.", "Periochae", [], "12385", "6955"),
 ],
 "Lucan.": [
   ("Phars.", "Pharsalia (De bello ciuili)", ["De bello ciuili"], "242", None),
   ("carm. Einsidl.", "Carmina Einsidlensia", [], "12183", "4886"),
   ("laus Pis.", "De laude Pisonis", [], "9960", "4976"),
 ],
 "Lucr.": [
   ("rer. nat.", "De rerum natura", [], "838", None),
 ],
 "Manil.": [
   ("astr.", "Astronomica", [], "6027", None),
 ],
 "Mart.": [
   ("lib. spect.", "Liber spectaculorum", [], "5691", None),
   ("epigr.", "Epigrammata", [], "2793", None),
   ("xen.", "Xenia", [], "", None),
   ("apoph.", "Apophoreta", [], "", None),
 ],
 "Mela": [
   ("chorogr.", "Chorographia (De situ orbis)", [], "311", None),
 ],
 "Nemes.": [
   ("cyn.", "Cynegetica", [], "5694", None),
   ("ecl.", "Eclogae", [], "5695", None),
 ],
 "Nep.": [
   # the surviving parts of De viris illustribus (stated exception on About)
   ("excell. duc.", "Liber de excellentibus ducibus exterarum gentium", [], "122", None),
   ("Att.", "Vita Attici", [], "122", None),
   ("epist.", "Epistula ad Sallustium (Ps.-Nepos)", [], "", None),
 ],
 "Ov.": [
   ("am.", "Amores", [], "5700", None),
   ("ars", "Ars amatoria", [], "5701", None),
   ("epist.", "Heroides (Epistulae)", [], "5704", None),
   ("fast.", "Fasti", ["last."], "5703", None),
   ("hal.", "Halieutica", [], "2526", None),
   ("Ib.", "Ibis", [], "481", None),
   ("medic.", "Medicamina faciei femineae", ["medie."], "5705", None),
   ("met.", "Metamorphoses", [], "3564", None),
   ("mir. mund.", "De mirabilibus mundi (Ps.-Ovid)", [], "", None),
   ("nux", "Nux", [], "11332", None),
   ("Pont.", "Epistulae ex Ponto", [], "1273", None),
   ("pulex", "De pulice (Ps.-Ovid)", [], "", None),
   ("rem.", "Remedia amoris", [], "5706", None),
   ("trist.", "Tristia", [], "470", None),
 ],
 "Pers.": [
   ("sat.", "Saturae", [], "2144", None),
   ("chol.", "Choliambi", [], "", None),
   ("Prob. uita Pers.", "Vita Persii (Probus)", [], "24275", "718"),
   ("Ps. Cornvt. comm. sat.", "Commentum Cornuti in Persium", [], "", None),
 ],
 "Petron.": [
   ("sat.", "Satyricon", [], "4413", None),
 ],
 "Phaedr.": [
   ("fab.", "Fabulae", ["îab."], "6040", None),
 ],
 "Plaut.": [
   ("Amph.", "Amphitruo", ["Ampli."], "5721", None),
   ("Asin.", "Asinaria", [], "5722", None),
   ("Aul.", "Aulularia", [], "6057", None),
   ("Bacch.", "Bacchides", ["Bach."], "5723", None),
   ("Capt.", "Captiui", [], "5724", None),
   ("Cas.", "Casina", [], "5725", None),
   ("Cist.", "Cistellaria", [], "5726", None),
   ("Curc.", "Curculio", ["Cure."], "5727", None),
   ("Epid.", "Epidicus", [], "6058", None),
   ("Men.", "Menaechmi", [], "5728", None),
   ("Merc.", "Mercator", ["Mere."], "5729", None),
   ("Mil.", "Miles gloriosus", [], "5730", None),
   ("Most.", "Mostellaria", [], "285", None),
   ("Pers.", "Persa", [], "11335", None),
   ("Poen.", "Poenulus", [], "5731", None),
   ("Pseud.", "Pseudolus", [], "5732", None),
   ("Rud.", "Rudens", ["Bud."], "5733", None),
   ("Stich.", "Stichus", [], "5734", None),
   ("Trin.", "Trinummus", [], "5735", None),
   ("Truc.", "Truculentus", ["True."], "6059", None),
   ("Vid.", "Vidularia", ["Tid."], "6060", None),
   ("Quer.", "Querolus (Aulularia)", [], "10674", "6121"),
 ],
 "Plin.": [
   ("hist. nat.", "Naturalis historia", ["hist", "nat."], "286", None),
   ("epist.", "Epistula ad Vespasianum (praefatio)", [], "", None),
   ("exc. Ebor.", "Excerpta Eboracensia", ["exe. Ebor."], "", None),
   ("med.", "Medicina Plinii", [], "21165", "9630"),
   ("rem. salut.", "De remediis salutaribus", [], "", None),
 ],
 "Plin. Min.": [
   ("epist.", "Epistulae", [], "1314", None),
 ],
 "Prop.": [
   ("eleg.", "Elegiae", [], "15674", None),
 ],
 "Publil.": [
   ("sent.", "Sententiae", [], "6125", None),
 ],
 "Quint.": [
   ("inst. orat.", "Institutio oratoria", [], "462", None),
   ("declam. min.", "Declamationes minores", [], "6081", None),
   ("declam.", "Declamationes maiores (Ps.-Quintilian)", ["dedam."], "22288", None),
 ],
 "Sall.": [
   ("Catil.", "De coniuratione Catilinae", ["Catii."], "991", None),
   ("Iug.", "Bellum Iugurthinum", ["lug."], "990", None),
   ("hist.", "Historiae", [], "1104", None),
   ("epist. ad Caes.", "Epistulae ad Caesarem senem (Ps.-Sallust)", [], "5805", "10428"),
   ("in Cic.", "Inuectiua in Ciceronem (Ps.-Sallust)", ["in Cie."], "6034", "10428"),
 ],
 "Sen.": [
   ("apocol.", "Apocolocyntosis", [], "5811", None),
   ("benef.", "De beneficiis", ["beneî."], "5812", None),
   ("clem.", "De clementia", ["dem."], "5813", None),
   ("contr.", "Controuersiae (Seneca rhetor)", [], "5809", "835"),
   ("contr. exc.", "Controuersiarum excerpta (Seneca rhetor)", ["eontr. exc.", "contr. exe."], "5808", "835"),
   ("copia", "De copia uerborum (Ps.-Seneca)", [], "31109", "7972"),
   ("dial.", "Dialogi", [], "5815", None),
   ("breu.", "De breuitate uitae", [], "11342", None),
   ("cons. Helu.", "Ad Heluiam de consolatione", [], "5817", None),
   ("cons. Marc.", "Ad Marciam de consolatione", [], "452", None),
   ("cons. Polyb.", "Ad Polybium de consolatione", [], "11343", None),
   ("const.", "De constantia sapientis", [], "5814", None),
   ("de otio", "De otio", [], "11345", None),
   ("ira", "De ira", [], "350", None),
   ("prouid.", "De prouidentia", [], "5818", None),
   ("tranquill.", "De tranquillitate animi", [], "5819", None),
   ("uita beata", "De uita beata", [], "11346", None),
   ("epist. Luc.", "Epistulae ad Lucilium", ["epist. Lue."], "4509", None),
   ("epist. Paul.", "Epistulae Senecae ad Paulum et Pauli ad Senecam (Ps.-Seneca)", [], "19288", "8540"),
   ("mon.", "Monita (Ps.-Seneca)", [], "", None),
   ("mor.", "De moribus (Ps.-Seneca)", [], "2773", "791"),
   ("nat.", "Naturales quaestiones", [], "456", None),
   ("paup.", "De paupertate (excerpts from the Epistulae)", [], "", None),
   ("prou.", "Prouerbia (Ps.-Seneca)", [], "", None),
   ("quat. uirt.", "De quattuor uirtutibus (Formula uitae honestae)", ["quat. uir."], "19290", "7972"),
   ("rem. fort.", "De remediis fortuitorum (Ps.-Seneca)", [], "19289", "791"),
   ("suas.", "Suasoriae (Seneca rhetor)", [], "5810", "835"),
   ("trag.", "Tragoediae", [], "", None),
   ("Ag.", "Agamemnon", [], "6082", None),
   ("Herc. f.", "Hercules furens", ["Here. f."], "6083", None),
   ("Herc. O.", "Hercules Oetaeus", ["Here. 0.", "Here. O.", "Herc. 0."], "11347", None),
   ("Med.", "Medea", [], "994", None),
   ("Oed.", "Oedipus", [], "1135", None),
   ("Phaedr.", "Phaedra", [], "6085", None),
   ("Phoen.", "Phoenissae", [], "6086", None),
   ("Thy.", "Thyestes", [], "6087", None),
   ("Tro.", "Troades", [], "6088", None),
 ],
 "Ser. Samm.": [
   ("med.", "Liber medicinalis", [], "19623", None),
   ("orat.", "Oratio auctoris libelli", [], "", None),
   ("prol.", "Prologus", [], "", None),
 ],
 "Sol.": [
   ("collect.", "Collectanea rerum memorabilium", [], "361", None),
   ("prol.", "Prologus", [], "", None),
   ("praef.", "Praefatio", ["praeî."], "", None),
   ("Norweg.", "Norwegiana", [], "", None),
   ("Pont.", "Pontica", [], "", None),
 ],
 "Stat.": [
   ("Ach.", "Achilleis", [], "5824", None),
   ("Silu.", "Siluae", [], "5825", None),
   ("Theb.", "Thebais", [], "5826", None),
 ],
 "Suet.": [
   ("uit. Caes.", "De uita Caesarum", [], "373", None),
   ("de uentis", "Versus de XII uentis", [], "", None),
   ("diff.", "Differentiae sermonum", [], "", None),
   ("uita Hor.", "Vita Horatii", [], "", None),
   ("uita Plin.", "Vita Plinii", [], "", None),
 ],
 "Tac.": [
   ("Agr.", "De uita Iulii Agricolae", [], "4409", None),
   ("ann.", "Annales", [], "381", None),
   ("hist.", "Historiae", [], "494", None),
 ],
 "Ter.": [
   ("Ad.", "Adelphoe", [], "5834", None),
   ("Andr.", "Andria", [], "1022", None),
   ("Eun.", "Eunuchus", [], "5835", None),
   ("Haut.", "Heauton timorumenos", [], "1218", None),
   ("Hec.", "Hecyra", [], "5836", None),
   ("Phorm.", "Phormio", ["Phonn."], "5837", None),
   ("Don. comm.", "Commentum Terenti (Donatus)", ["Don. comm. Andr.", "Don. comm. Eun.", "Don. comm. Ad.", "Don. comm. Hec.", "Don. comm. Phorm."], "6649", "261"),
   ("Evgr. comm.", "Commentum in Terentium (Eugraphius)", ["Evgr. comm. Andr.", "Evgr. comm. Eun.", "Evgr. comm. Haut.", "Evgr. comm. Ad.", "Evgr. comm. Hec.", "Evgr. comm. Phorm."], "31142", "5962"),
 ],
 "Tib.": [
   ("eleg.", "Elegiae", [], "4497", None),
 ],
 "Val. Fl.": [
   ("Argon.", "Argonautica", [], "6037", None),
 ],
 "Val. Max.": [
   ("facta et dicta", "Facta et dicta memorabilia", ["facta", "dicta"], "415", None),
 ],
 "Varro": [
   ("ling.", "De lingua Latina", [], "486", None),
   ("rust.", "Res rusticae", [], "5336", None),
   ("prou.", "Prouerbia (Ps.-Varro)", [], "", None),
 ],
 "Verg.": [
   ("Aen.", "Aeneis", [], "1078", None),
   ("ecl.", "Eclogae (Bucolica)", ["eel."], "1042", None),
   ("georg.", "Georgica", [], "1077", None),
   ("Aetna", "Aetna", [], "5961", "10129"),
   ("catal.", "Catalepton", [], "5849", "5098"),
   ("ciris", "Ciris", [], "5963", "5098"),
   ("copa", "Copa", [], "5964", "5098"),
   ("culex", "Culex", [], "5962", "5098"),
   ("dirae", "Dirae", [], "5966", "5098"),
   ("Lydia", "Lydia", [], "5967", "5098"),
   ("moret.", "Moretum", [], "5965", "5098"),
   ("Priapea", "Priapea", [], "5968", "5098"),
   ("Priapeum", "Priapeum 'Quid hoc noui est'", [], "", None),
   ("est et non", "De est et non", ["est", "non"], "", None),
   ("ros. nasc.", "De rosis nascentibus", ["ros. nase."], "", None),
   ("uir bon.", "De institutione uiri boni", [], "", None),
   ("Don. uita Verg.", "Vita Vergilii Donatiana", [], "5612", "261"),
   ("Prisc. part.", "Partitiones XII uersuum Aeneidos (Priscian)", [], "19559", "715"),
   ("uita Bern.", "Vita Vergilii Bernensis", [], "", None),
   ("uita Gud. I", "Vita Vergilii Gudiana I", [], "", None),
   ("uita Gud. II", "Vita Vergilii Gudiana II", [], "", None),
   ("uita Gud. III", "Vita Vergilii Gudiana III", [], "", None),
   ("uita Monac.", "Vita Vergilii Monacensis", ["uita Monae."], "", None),
   ("uita Noric.", "Vita Vergilii Noricensis", [], "", None),
 ],
 "Vitr.": [
   ("arch.", "De architectura", [], "420", None),
   ("Cet. Fav. epit.", "Epitome of Vitruvius (Cetius Faventinus)", [], "", None),
 ],
}


def tm_review():
    """(author_abbr, key) -> (tm_work_id, tm_author_id) for every work-level id
    TM supplied or corrected in its review."""
    out = {}
    path = os.path.join(AUTH, "tm_review.csv")
    if os.path.exists(path):
        for r in csv.DictReader(open(path, encoding="utf-8")):
            if (r["kind"] in ("work", "work_unlinked") and r["applied"] == "yes"
                    and r["decision"] in ("supplied", "corrected") and r["tm_id"]):
                out[(r["author_abbr"], r["mo_key"])] = (r["tm_id"], r["tm_author_id"])
    return out


def main():
    # Hades lookup: authorwork_id -> row (the row names TM's author of the work)
    hades = {r["authorwork_id"]: r for r in csv.DictReader(open(HADES))}
    review = tm_review()

    rows, miss, pending = [], [], []
    for ab, works in CUR.items():
        aid = TM_AUTHOR.get(ab, "")
        for key, title, aliases, twid, tauth in works:
            from_tm = (ab, key) in review
            if from_tm:
                twid, tauth = review[(ab, key)][0], review[(ab, key)][1] or tauth
            tm_title = y1 = y2 = genre = ""
            if twid:
                h = hades.get(twid)
                if h:
                    tauth = tauth or h["author_id"]
                    if tauth != h["author_id"]:
                        miss.append(f"{ab} {key}: TM {twid} is filed under author {h['author_id']} in Hades, we give {tauth}")
                    tm_title, y1, y2, genre = (h["title"], h["work_y1"],
                                               h["work_y2"], h["genre"])
                elif from_tm:
                    pending.append(f"{ab} {key}: TM {twid} (newer than the Hades export)")
                else:
                    tauth = tauth or aid
                    miss.append(f"{ab} {key}: TM {tauth}/{twid} not found in Hades")
            rows.append({
                "author_abbr": ab, "key": key, "title": title,
                "aliases": "|".join(aliases),
                "tm_author_id": tauth if twid else "",
                "tm_work_id": twid,
                "tm_title": tm_title, "work_y1": y1, "work_y2": y2,
                "genre": genre,
            })

    out = os.path.join(AUTH, "works.csv")
    cols = ["author_abbr", "key", "title", "aliases", "tm_author_id",
            "tm_work_id", "tm_title", "work_y1", "work_y2", "genre"]
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)

    linked = sum(1 for r in rows if r["tm_work_id"])
    print(f"wrote {len(rows)} works ({linked} TM work-linked) to {out}")
    if miss:
        print("MISSING TM lookups:")
        for m in miss:
            print("  " + m)
    if pending:
        print(f"{len(pending)} TM-supplied authorwork ids await TM's next export (author/title empty):")
        for m in pending:
            print("  " + m)


if __name__ == "__main__":
    main()
