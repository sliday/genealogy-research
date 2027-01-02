"""Check when the scan log asks before a step, and how it tells the end of a book from the end of a search. All cases are fictional."""
import io
import json
import tempfile
import time
import unicodedata
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts import scan_log

ADVICE = "Get the user's approval before you send, pay or upload."
# Ordinary reading. No question, in nine languages.
READING = """
Use the FamilySearch film for 1805
Try FamilySearch for the second copy
Switch to the FamilySearch copy
Locate the 1805 book on FamilySearch
Go to FamilySearch film 7764 image 30
Transcribe the act from the FamilySearch image
Translate the FamilySearch record and note the names
Read the FamilySearch film and save the image
Search Ancestry and compare the changes in the two copies
Open the link on FamilySearch and read on
Check the post on Geni
Search Ancestry and send the result to the user
Search Ancestry and tell the user what you found
Read the FamilySearch film and ask the user which village fits
Draft the Ancestry message and ask the user to send it
Read the tree on Geni, but do not change it
Search Ancestry and make a list of changes
Open the FamilySearch image and log the page
Show the user the planned Ancestry rows
List the planned Ancestry changes for the user
List the facts to add to Ancestry
Write the planned Ancestry changes in online-changes.md
Prepare the planned rows for Ancestry
Write the planned rows for Ancestry to online-changes.md and ask the user
Prepare the planned rows for Ancestry and show them to the user
Search Ancestry, order the results by date
Procurar os pais no Ancestry
Procurar no FamilySearch o casamento de João e Maria, nascidos em 1805
Pesquisar no FamilySearch o casamento
Ver a imagem 12 no FamilySearch
Ler os casamentos no FamilySearch e anotar as datas
Abrir o filme do FamilySearch e adicionar às notas
Ver a árvore no Ancestry sem alterar nada
Comparar a imagem do FamilySearch com a certidão
Procurar no Ancestry a publicação de 1901
Ver no Geneanet a carta enviada em 1890
Procurar no Ancestry e enviar o resultado ao utilizador
Buscar el matrimonio en FamilySearch
Leer los bautismos en FamilySearch y anotar los nombres
Ver la imagen 9 en Ancestry y comparar
Abrir FamilySearch y añadir a las notas
Mirar el árbol en Geni, no cambiar nada
Buscar en Ancestry la publicación
Chercher le mariage sur Geneanet
Lire les mariages sur Geneanet
Voir l'image 9 sur FamilySearch et noter la date
Consulter l'arbre sur Geneanet sans rien modifier
Ouvrir Geneanet et ajouter dans les notes
Comparer les archives publiques avec Ancestry
Leggere i matrimoni su FamilySearch
Cercare Rosa Mill su Ancestry
Aprire FamilySearch e aggiungere i dati nelle note
Guardare l'albero su Geni, non modificare nulla
Suche die Heirat bei FamilySearch
Lies die Taufen bei FamilySearch und vergleiche die Namen
Öffne FamilySearch und die Daten in die Notizen eintragen
Vergleiche die andern Kopien bei FamilySearch
Prüfe den Baum bei Geni, nichts ändern
Szukaj ślubu w FamilySearch
Sprawdź drzewo na Geni i porównaj daty
Przeczytaj film FamilySearch i dodaj daty do notatek
Obejrzyj drzewo na MyHeritage, nic nie zmieniaj
Искать брак на FamilySearch
Прочитать метрику на FamilySearch и добавить в заметки
Посмотреть дерево на Geni, ничего не менять
Открыть FamilySearch и загрузить изображение с FamilySearch
Шукати шлюб на FamilySearch
Прочитати метрику на FamilySearch і додати до нотаток
Переглянути дерево на Geni, нічого не змінювати
Знайди Марію на MyHeritage
""".strip().splitlines()
# A change, an upload, a message, an order or a payment, also late in the step.
CHANGING = """
Log in to Ancestry
Use the FamilySearch film and attach image 9
Use Ancestry to order the certificate
Use the Ancestry free trial
Go to Ancestry and log in
Go to Ancestry and make the planned changes
Try uploading image 9 to Ancestry
Switch to Ancestry & add Rosa
Transcribe the FamilySearch image, then message cousin Eva
Search Ancestry and write to Eva Roe
Search Ancestry and pay the fee
Read the FamilySearch film and order the certificate
Open Ancestry, add the date to the log and attach the image to Rosa
Search Ancestry and send the letter to the user's cousin
Go to Ancestry and set the father of Rosa to Jan
Go to Ancestry and save the record to my tree
Show the Ancestry image to cousin Eva
List the changes and make them on Ancestry
Make the planned Ancestry changes
Prepare and save the changes on Ancestry
Prepare the changes on Ancestry
Show the user the planned Ancestry rows and add them
List the planned Ancestry changes, then upload them
Write the planned Ancestry changes in online-changes.md and save the changes on Ancestry
Atualizar a árvore no Ancestry
Anexar a imagem ao perfil no Ancestry
Abrir a imagem 9 no Ancestry e anexar ao perfil
Ver a imagem 12 no FamilySearch e anexar ao perfil
Ver a imagem 12 no FamilySearch e anexá-la ao perfil
Procurar no Ancestry e enviar mensagem ao primo
Ler o filme do FamilySearch, encomendar a certidão
Ver o perfil no Geni e guardar as alterações
Abrir o Ancestry e pagar a assinatura
Abrir o Ancestry, adicionar às notas e carregar a imagem
Ver a árvore no Geni e publicar
Procurar no Ancestry e escrever ao arquivo
Abrir o Geni e marcar a Rosa como falecida
Abrir Ancestry y adjuntar la imagen al perfil
Buscar en FamilySearch y añadirla al árbol
Ver la imagen en Ancestry y subirla
Leer el acta en FamilySearch y enviar un mensaje a Eva
Buscar en Ancestry y comprar el certificado
Buscar en Geneanet y corregir el perfil
Lire l'acte sur Geneanet et l'ajouter au profil
Voir l'image sur FamilySearch puis envoyer un message à Eva
Ouvrir Geneanet et mettre à jour l'arbre
Chercher sur Geneanet, payer l'abonnement
Chercher sur Geneanet et commander l'acte
Leggere l'atto su FamilySearch e aggiungerlo al profilo
Aprire Ancestry e caricare la foto
Cercare su Ancestry e inviare un messaggio a Eva
Cercare su Ancestry e ordinare il certificato
Vedere l'albero su Geni e correggere la data
Öffne Ancestry und lade Bild 9 hoch
Suche bei Ancestry und Bild 9 an das Profil anhängen
Lies den Film bei FamilySearch und schreibe an Eva
Suche bei Ancestry und bestelle die Urkunde
Öffne den Baum bei Geni, Datum ändern
Otwórz Ancestry i dodaj metrykę do profilu
Sprawdź FamilySearch i wyślij wiadomość do Ewy
Szukaj na Ancestry, potem zapłać za odpis
Zobacz drzewo na Geni i popraw datę
Przeczytaj akt na FamilySearch i zamów odpis
Открыть Ancestry и прикрепить снимок к профилю
Найти на Geni и исправить дату
Искать на Ancestry и написать тёте
Прочитать акт на FamilySearch и заказать копию
Посмотреть на MyHeritage, затем оплатить подписку
Відкрити Ancestry і додати знімок до профілю
Знайти на Geni і виправити дату
Шукати на Ancestry та написати тітці
Прочитати акт на FamilySearch і замовити копію
Переглянути дерево на Geni й об'єднати профілі
""".strip().splitlines()


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.log = self.root / "scan-log.jsonl"

    def run_log(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = scan_log.main(["--case-dir", str(self.root), *map(str, args)])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def put(self, image, next=None, *extra, unit="Vale, births 1880", status="read"):
        return self.run_log("--unit", unit, "--image", image, "--status", status, "--note", "none", *(["--next", next] if next else []), *extra)

    def save(self, *args, **options):
        code, out, err = self.put(*args, **options)
        self.assertEqual(code, 0, err)
        return out, err

    def resume(self, *extra, unit="Vale, births 1880"):
        code, out, err = self.run_log("--unit", unit, "--resume", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out), err


class TestApproval(unittest.TestCase):
    def test_table_of_steps(self):
        """Q2053, Q2054, Q2055, Q2056: reading is quiet and a change asks, in nine languages."""
        self.assertGreaterEqual(min(len(READING), len(CHANGING)), 60)
        self.assertEqual([step for step in READING if scan_log.needs_approval(step)], [])
        self.assertEqual([step for step in CHANGING if not scan_log.needs_approval(step)], [])
        self.assertEqual([step for step in CHANGING if not scan_log.needs_approval(unicodedata.normalize("NFD", step.upper()))], [])

    def test_result_for_the_user(self):
        """Q2056"""
        for step in ("Send the result to the user", "Share the summary with the user", "Message the user with the result", "please send the two readings to the user."):
            self.assertFalse(scan_log.needs_approval(step), step)
            self.assertEqual(scan_log.approval_advice(step), "", step)
        for step in ("Send the result to the user's cousin", "Send the letter to the archive and tell the user", "Send the result to Eva and the user", "Send the letter to the archive to the user",
                     "Share the tree on Ancestry with the user", "Share the summary with the user and Eva", "Send the user guide to Eva", "Message Eva with the result", "Send the fee to the user"):
            self.assertTrue(scan_log.needs_approval(step), step)

    def test_second_action_is_never_hidden(self):
        """A message to the user, a local source, a colon, a capital or a condition hides no change."""
        for step in ("Send Kit DNA then reply to the user", "Message the user with DNA then upload it", "Message the user with DNA upload it", "Message the user with DNA, pay the fee", "Use Ancestry and upload DNA in my folder",
                     "Use Ancestry and attach the scan in my folder", "Use Ancestry: upload to her profile", "Use Ancestry: pay for scans", "Use Ancestry: order from Kit", "Use Ancestry: message to Kit", "Use Ancestry - pay for scans",
                     "Go to Ancestry. Set Liv as mother", "Open Ancestry. Set Liv as mother", "List Ancestry changes and save them online", "Send cash to the user", "Email DNA to the user with Kit copied", "Send Kit DNA instead of replying to the user", "Send 10 CAD to the user",
                     "Use Ancestry before uploading DNA", "Try erasing an Ancestry profile", "Try placing an order on Ancestry", "Go to Ancestry for an upload of DNA", "Search Ancestry before submitting DNA", "Send 50 to the user", "Send $50 to the user",
                     "Procurar no Ancestry e enviar dinheiro ao utilizador", "Abrir o Ancestry e carregar o DNA na minha pasta", "Try purchasing an Ancestry kit", "Try emailing an Ancestry match",
                     "Search Ancestry and if found attach it", "Suche bei Ancestry, dann lade Eva ein", "Öffne Ancestry und lade Bild 9 und 10 hoch", "Read FamilySearch film 9 and add Rosa to the log and to the tree",
                     "Open Ancestry and add Rosa to the log and Ancestry"):
            self.assertTrue(scan_log.needs_approval(step), step)
        for step in ("Find Hoch on Ancestry", "Find Rosa and Hoch on Ancestry", "Search Ancestry and order by name", "Öffne Ancestry und lade das Bild herunter", "Öffne Ancestry und lade ein Bild herunter",
                     "Find births in Senden on Ancestry", "Search Ancestry and order results by surname", "Use Ancestry without changing anything", "Use the FamilySearch place index", "Ler o assento no FamilySearch e perguntar ao utilizador", "Send the full text to the user", "Send the baptism link to the user", "Send it to the user", "Go to FamilySearch film of St. Mary",
                     "Locate on FamilySearch: Rosa Mill", "Open Ancestry and add the date in the log", "Open Ancestry and add the scan in my folder to the log", "Open Ancestry and add the date to the log and open the tree",
                     "Search Ancestry and if found note the page"):
            self.assertFalse(scan_log.needs_approval(step), step)

    def test_repeated_words_are_fast(self):
        """A file name with hyphens took a quarter of a second, and longer ones minutes."""
        start = time.process_time()
        for word in ("marriage-certificate", "marriage-certificate.pdf", "a.b.c", "to the user", "write", "write a in", "lade", "lade hoch", "births and", "de Vila"):
            for joint in (" ", "-", "."):
                for lead in ("Message the user with ", "Send ", "Open Ancestry and add it to the log and ", "Go to Ancestry ", "Read the marriages in "):
                    scan_log.needs_approval(lead + joint.join([word] * 2000))
                    scan_log.approval_advice(lead + joint.join([word] * 2000))
        self.assertLess(time.process_time() - start, 15)

    def test_step_that_reads_the_next_book(self):
        """Q2057"""
        for step in ("Read the marriages 1801-1820 in Afife", "Read the baptisms 1774-1790, images 1 to 60", "Continue with the marriages of Afife 1774-1790", "Ler os casamentos de Afife 1774-1790",
                     "Ler os óbitos 1800-1820 de Vila Nova, imagens 1 a 40", "Continuar com os batismos 1790", "Abrir a imagem 9", "Go on with the deaths 1800-1820", "Read the marriages in Afife 1801-1820."):
            self.assertEqual((scan_log.needs_approval(step), scan_log.approval_advice(step)), (False, ""), step)
        for step in ("Read the marriages with Anna Roe", "Read the marriages and write to Kit", "Enviar o pedido ao arquivo", "Ler os casamentos de Afife e enviar ao primo", "Read the marriages in Afife, then mail them",
                     "Read the marriages 1801-1820 in Afife and pay", "Ler os casamentos ao primo", "Read the marriages of Afife to Kit", "Enviar os casamentos de Afife 1774"):
            self.assertEqual(scan_log.approval_advice(step), ADVICE, step)

    def test_long_steps_are_fast(self):
        """Q2053"""
        start = time.process_time()
        for text in ("anexar " * 20000, "e anexar " * 20000, "nas notas " * 15000, "and send the " * 12000, "a" * 150000, "to the user " * 12000, ", ; . " * 25000, "save changes " * 12000, "no nas em " * 15000,
                     "write a " * 20000, "- " * 50000, "a_" * 60000):
            for lead in ("Open Ancestry ", "Send ", "Write Ancestry ", "Prepare ", "Read the marriages in "):
                scan_log.needs_approval(lead + text)
                scan_log.approval_advice(lead + text)
        self.assertLess(time.process_time() - start, 20)


class TestSave(Log):
    def test_image_at_the_stop_point_needs_no_next(self):
        """Q2058"""
        self.save(1, 2, "--stop-after", 2, "--then", "Report the find")
        before = self.log.read_bytes()
        code, _, err = self.put(9)
        self.assertEqual(code, 2)
        self.assertIn("This save lacks --next", err)
        self.assertEqual(self.log.read_bytes(), before)
        out, err = self.save(2)
        self.assertEqual(json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["next"], "3")
        self.assertIn("Stop point reached: 2 images logged, limit 2. Do this now: Report the find\n", err)
        self.assertEqual(self.put(9)[0], 2)

    def test_other_question_on_the_same_book(self):
        """Q2061"""
        book = "Mill, batismos 1732-1773"
        for word in ("pesquisa", "procura", "búsqueda", "busqueda", "search"):
            self.log.unlink(missing_ok=True)
            self.save(1, 2, unit=f"{book}, {word} Lima")
            err = self.save(1, 2, unit=f"{book}, {word} Vaz")[1]
            self.assertIn("Its pages do not count as read for the new question.", err, word)
            self.assertNotIn("log this image again", err, word)
        self.log.unlink()
        self.save(1, 2, unit="Carreiro, batismos 1732-1773, pesquisa Vaz")
        self.assertIn("log this image again under that label", self.save(1, 2, unit="Carreirro, batismos 1732-1773, pesquisa Vaz")[1])
        for kind in ("óbitos", "casamentos", "batismos", "baptismos", "defunciones", "matrimonios", "battesimi", "morti", "deaths"):
            self.log.unlink()
            self.save(1, 2, unit="Carreiro 1732-1773")
            self.assertNotIn("be the same book", self.save(1, 2, unit=f"Carreiro 1732-1773, {kind}")[1], kind)
        self.assertIn("may be the same book", self.save(1, 2, unit="Carreiro 1732-1773, read in May")[1])

    def test_images_opened_for_their_date(self):
        """Q2063"""
        self.save(10, 120, "--year", 1703, "--stop-after", 6, "--then", "Report", status="triaged")
        self.save(120, 71, "--year", 1752, status="triaged")
        self.save(130, 71, status="triaged")
        for image in (71, 72):
            self.save(image, image + 1)
        found, _ = self.resume()
        self.assertEqual((found["pending"], found["dated_only"]), ({"130": "triaged"}, ["10", "120"]))
        self.assertEqual(found["stop_point_images"], {"read": 2, "pending": 1, "dated_only": 2})
        self.assertIn("The lowest image still open is 73.", self.put(80)[2])
        err = self.save(73, 74)[1]
        self.assertIn("6 images logged, limit 6. Of these, 3 are read, 2 were opened only for their date and 1 pending: 130 (triaged).", err)
        self.assertEqual(json.loads(self.run_log("--list-units")[1])["units"][0]["pending"], 1)
        self.assertIn("still open in this unit: not fully read: 130 (triaged);", self.save(74, "end of book", "--stop-after", 90, "--then", "Report")[1])
        self.save(10, 75, status="partial")
        self.assertEqual(self.resume()[0]["pending"], {"10": "partial", "130": "triaged"})
        self.save(10, 75, "--year", 1703, status="triaged")
        self.assertIn("10", self.resume()[0]["pending"])
        self.save(120, 75, "--year", "unknown", status="triaged")
        self.assertIn("120", self.resume()[0]["pending"])

    def test_dated_image_in_the_plan_still_waits(self):
        """Q2063: nobody has read it, so the range and the next image keep it."""
        self.save(3, 1, "--year", 1703, status="triaged")
        self.save(90, 1, "--year", 1790, status="triaged")
        found, _ = self.resume("--range", 1, 5)
        self.assertEqual((found["pending"], found["dated_only"]), ({"3": "triaged"}, ["90"]))
        found, _ = self.resume("--range", 1, 5, "--summary")
        self.assertEqual((found["read"], found["pending"], found["unlogged"]), (0, 1, 4))
        self.save(1, 2)
        self.save(2, 3)
        self.assertNotIn("next_unlogged", self.resume()[0])

    def test_dated_image_in_a_later_group(self):
        """The count and the list name the same images."""
        self.save(1, 2, "--year", 1800, status="triaged")
        self.save("1-2", 3, status="triaged")
        result, _ = self.resume()
        self.assertEqual((result["pending"], "dated_only" in result), ({"1-2": "triaged"}, False))
        code, out, err = self.run_log("--list-units")
        unit = json.loads(out)["units"][0]
        self.assertEqual((code, unit["pending"], "dated_only" in unit), (0, 2, False), err)

    def test_mark_on_a_dated_image(self):
        """Q2063: the mark repeats the entry without its year."""
        self.save(3, 90, "--year", 1703, "--stop-after", 1, "--then", "Report", status="triaged")
        self.assertEqual(self.run_log("--unit", "Vale, births 1880", "--then", "done")[0], 0)
        self.assertEqual(self.resume()[0]["pending"], {})

    def test_last_page_in_more_languages(self):
        """Q2059"""
        for step in ("última página", "ultima página", "Última imagem", "dernière page", "última imagen", "ultima pagina", "ultima immagine", "última folha do livro", "dernière image du registre", "a última página.", "ultima pagina del libro", "última página, em branco"):
            self.assertTrue(scan_log.names_end(step), step)
        for step in ("última página do índice, depois o livro 4", "página 12", "última página do índice", "última página, depois o livro 4", "dernière page de l'acte 9", "penúltima página", "ver a última página", "última vontade"):
            self.assertFalse(scan_log.names_end(step), step)
        self.save(6, 7, "--stop-after", 9, "--then", "Report", status="partial")
        out, err = self.save(7, "última página")
        self.assertEqual(out, "")
        self.assertIn("The book ended before the stop point, after 2 images. If the search ends here, take the agreed step: Report\n", err)
        self.assertIn("not fully read: 6 (partial)", err)
        self.assertTrue(self.resume()[0]["stop_point"]["ended"])

    def test_search_that_found_its_answer(self):
        """Q2062"""
        self.save(1, 2, unit="Mill, births 1870")
        self.save(1, 2, "--stop-after", 60, "--then", "Draft the request")
        out, err = self.save(2, "search finished")
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("The search ended after 2 images. "), err)
        self.assertNotIn("book ended", err)
        self.assertNotIn("Draft the request", err)
        found, err = self.resume()
        self.assertEqual(found["stop_point"]["then"], "Draft the request")
        self.assertNotIn("Draft the request", err)
        out, err = self.run_log("--list-units")[1:]
        self.assertEqual(err.splitlines()[-1], "'Vale, births 1880', image 2. Next: none, the search ended")
        self.assertIn("finished units last", err)
        self.assertEqual(self.save(2, "search finished", "--then", "done"), ("The search ended after 2 images.\n", ""))
        self.save(2, "end of book", "--stop-after", 50, "--then", "Draft the request")
        self.assertIn("take the agreed step: Draft the request", self.save(2, "end of book")[1])
        self.save(3, 4)
        self.assertNotIn("search_ended", self.resume()[0]["stop_point"])
        self.assertIn("The search ended after 4 images.", self.save(4, "search finished", "--stop-after", 4, "--then", "Draft the request")[1])

    def test_page_with_a_portuguese_short_form(self):
        """Q2060"""
        for old in ("fl. 14v", "fls. 14v", "fólio 14v", "folha 14 verso", "f. 14v", "FL. 14 V"):
            self.log.unlink(missing_ok=True)
            self.save(old, "15r", status="partial")
            self.assertIn(f"{old} is already logged as partial", self.save("14v", "15r")[1], old)
        for other in ("p. 14v", "img 14v", "fl. 15v", "fl. 14r", "folha 14 recto"):
            self.log.unlink(missing_ok=True)
            self.save(other, "15r", status="partial")
            self.assertNotIn("already logged", self.save("14v", "15r")[1], other)


if __name__ == "__main__":
    unittest.main()
