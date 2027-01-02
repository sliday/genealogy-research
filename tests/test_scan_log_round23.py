"""Check approval, the next image, the stop point, notes and open images in the scan log, and damaged scans in a contact sheet. All cases are fictional."""
import contextlib
import io
import json
import random
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from scripts import scan_log, scan_montage

try:
    from PIL import Image
except ImportError:
    Image = None

ADVICE = "Get the user's approval before you send, pay or upload."
UNIT = "Vale, births 1880"
# Paying, ordering, sending and changes online, in each language of the word lists.
ASKING = """
Pagar a certidão no Civil Online
Enviar o pedido ao arquivo
Encomendar a cópia
Pedir a certidão ao arquivo
Ler o livro seguinte e pagar a taxa
Redigir o pedido e enviar ao arquivo
Enviar o resumo ao primo
Enviar o resumo ao utilizador e ao primo
Enviar dinheiro ao utilizador
Pagar a lista ao utilizador
Pedir ao utilizador e ao arquivo a data
Escrever ao arquivo
Carregar a imagem no perfil
Atualizar a árvore online
Paga la tasa
Envía la carta al archivo
Comprar el certificado
Corregir el árbol en línea
Payer les frais
Commande l'acte
Envoyer la demande aux archives
Ajouter la mère au profil
Ordinare la copia
Ordina la copia
Inviare la richiesta all'archivio
Gebühr bezahlen
Die Urkunde beim Standesamt bestellen
Brief an das Archiv schicken
Schreiben an das Archiv
An das Archiv schreiben und im Protokoll notieren
Das Foto hochladen
Korrigiere den Stammbaum
Wyślij list do archiwum
Zamów odpis aktu
Przeczytaj śluby i wyślij je
Napisz raport do archiwum
Popraw drzewo
Написать в архив
Заказать копию
Исправить дерево
Оплатити копію
Написати тітці
Pay the fee on Civil Online
""".strip().splitlines()
# Reading, saving here, and a plain result for the user.
LOCAL = """
Enviar o resumo ao utilizador
Enviar os resultados ao utilizador.
Enviar ao utilizador o resumo
Enviar a lista de imagens ao utilizador
Pedir ao utilizador a data do casamento
Perguntar ao utilizador qual livro segue
Redigir o pedido e pedir ao utilizador para enviar
Ler a carta enviada em 1890
Corrigir a data nas notas
Atualizar a árvore no relatório
Aceitar a leitura
Enviar el resumen al usuario
Compra de 1850: leer el contrato
Escribir a mano la lista
Envoyer le résumé à l'utilisateur
Télécharger l'image dans le dossier
Inviare il riassunto all'utente
Ordinare le immagini per data
Die Zusammenfassung an den Nutzer senden
Dem Nutzer die Liste schicken
Den Bericht schreiben
Das Schreiben lesen
Lade das nächste Bild
In drei Teilen lesen
Wyślij podsumowanie użytkownikowi
Napisz raport
Przeczytaj śluby 1840
Отправить итоги пользователю
Написать отчёт
Исправить название деревни
Прочитать браки 1840
Надіслати звіт користувачу
Draft the request and ask the user to send it
Update the tree
""".strip().splitlines()
# No act, no cost and no receiver, so the word about approval would only add noise.
NO_ADVICE = """
Make the archive visit list
Show all planned rows
Recommend the next book
Mostrar os resultados
Mostrar os resultados ao utilizador
Report
Retry the blocked images
Show all planned rows and recommend the next book
Search the index for Rosa Mill
Read the parish register of Mill
Ler o livro seguinte
Przeczytaj następną księgę
Читать следующую книгу
Lies das nächste Buch
""".strip().splitlines()
WITH_ADVICE = ["Draft the request and ask the user to send it", "Update the tree", "Draft the request", "Show Eva the photo", "Show the cousin the photo", "Show the finds to Eva", "Show the finds to the user's cousin",
               "Read the book and hire a researcher", "Ler os casamentos de Afife e oferecer dinheiro", "Open an account at the archive",
               "Mostrar a Eva a foto", "Zeige Eva das Bild", "Kirjoita arkistoon", "Read the index and get in touch with Eva", "Report the grave to the website", "Check the births on Ancestry",
               "Read the next book, marriages 1840-1845", "Show the finds to the user and ask which book comes next", "Read the next book and ask the user which line to follow"]


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.log = self.root / "scan-log.jsonl"

    def run_log(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = scan_log.main(["--case-dir", str(self.root), *map(str, args)])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def put(self, image, next=None, *extra, unit=UNIT, status="read", note="none"):
        return self.run_log("--unit", unit, "--image", image, "--status", status, "--note", note, *(["--next", next] if next else []), *extra)

    def save(self, *args, **options):
        code, out, err = self.put(*args, **options)
        self.assertEqual(code, 0, err)
        return out, err

    def resume(self, *extra, unit=UNIT):
        code, out, err = self.run_log("--unit", unit, "--resume", *extra)
        self.assertEqual(code, 0, err)
        return json.loads(out), err

    def notes(self, *extra, unit=UNIT):
        return self.run_log("--unit", unit, "--resume", "--list-notes", *extra)[1].splitlines()

    def last_next(self):
        return json.loads(self.log.read_text(encoding="utf-8").splitlines()[-1])["next"]

    def asks_for_next(self, *args, **options):
        before = self.log.read_bytes()
        code, _, err = self.put(*args, **options)
        self.assertEqual(code, 2, (args, options))
        self.assertIn("This save lacks --next", err)
        self.assertEqual(self.log.read_bytes(), before)


class TestApproval(Log):
    def test_steps_in_all_languages(self):
        """Q2159"""
        self.assertEqual([step for step in ASKING if not scan_log.needs_approval(step)], [])
        self.assertEqual([step for step in ASKING if not scan_log.needs_approval(step.upper())], [])
        self.assertEqual([step for step in LOCAL if scan_log.needs_approval(step)], [])

    def test_question_in_each_message(self):
        """Q2159"""
        step = "Pagar a certidão no Civil Online"
        err = self.save(1, 2, "--stop-after", 1, "--then", step)[1]
        self.assertIn(f"ask the user to approve this step now: {step}\n", err)
        self.assertNotIn(ADVICE, err)
        self.assertEqual(self.resume()[1], f"Stop point reached after 1 image. Ask the user to approve this step now: {step}\n")
        self.save(1, 2, unit="Mill")
        self.assertIn("its step needs approval", self.run_log("--list-units")[2])
        self.save(1, "end of book", "--stop-after", 9, "--then", step)
        self.assertIn(f"ask the user to approve the agreed step: {step}\n", self.save(1, "end of book")[1])

    def test_sentence_about_approval(self):
        """Q2158"""
        self.assertEqual([step for step in NO_ADVICE if scan_log.approval_advice(step) or scan_log.needs_approval(step)], [])
        self.assertEqual([step for step in WITH_ADVICE if scan_log.approval_advice(step) != ADVICE], [])
        self.assertEqual([step for step in ASKING if scan_log.approval_advice(step) != ADVICE], [])
        self.assertTrue(scan_log.needs_approval("Pay the fee"))
        self.assertNotIn("approval", self.save(1, 2, "--stop-after", 1, "--then", NO_ADVICE[0])[1])
        self.assertIn(ADVICE, self.save(1, 2, "--stop-after", 1, "--then", "Update the tree")[1])

    def check_steps(self, **wanted):
        for name, steps in wanted.items():
            for step in steps:
                found = "asks" if scan_log.needs_approval(step) else "hint" if scan_log.approval_advice(step) else "quiet"
                self.assertEqual(found, name, step)

    def test_fault_2_second_receiver(self):
        self.check_steps(asks=("Читати Geni і надіслати звіт користувачу, сестрі", "Enviar o resumo ao utilizador, à prima", "Enviar o resumo ao utilizador, à prima e ao arquivo"),
                         hint=("Читати Geni і надіслати звіт користувачу", "Enviar o resumo ao utilizador, depois ler o livro seguinte"))

    def test_round_2_fault_1_each_part_on_its_own(self):
        self.check_steps(asks=("Search for Ava? Publish her birth record", "Search for Ava? Send her photo", "Search for Ava? Update Her Tree Online", "Search for Ava? Pay $5", "Search for Ava? Order the record",
                               "Read in Paris;Pay", "Read the names! Pay the fee", "Read St. Mary register. Pay the fee", "Ler o livro? Pagar a taxa", "Lire le livre puis commander une copie", "Прочитать книгу! Оплатить сбор",
                               "Abrir a página para pagar a taxa", "Leer el libro y a la prima enviar la lista", "Die Seite öffnen, um die Gebühr zu bezahlen", "Read names and order certificates", "Read the page; order books from Ava"),
                         hint=("Search for Ava? Ring her", "Is this Ava? Read the next page"),
                         quiet=("Read the page; compare the names", "Read folio 4. Compare the names"))

    def test_round_3_one_part_that_is_not_plain_keeps_the_reminder(self):
        signs = ("… ", "... ", ". ", "; ", ";", ": ", " | ", "\n", " -> ", " → ", " => ", " > ", " - ", " – ", "—", ", ", "? ", "! ", " & ", " / ", " (", " • ")
        table = (("Search for Ava", "then and", "Pay $5;Order the record;Send her photo;Publish her birth record;Email details of her children;Share details of her birth;Update Her Tree Online;Ring her"),
                 ("Ler em Lisboa", "e depois", "Pagar;Enviar o relatório;Publicar os resultados"), ("Leer en Madrid", "y luego", "Pagar;Enviar el informe;Publicar los resultados"),
                 ("Lire le livre de Paris", "et puis", "Payer;Envoyer le rapport;Publier les résultats"), ("Leggere il libro di Roma", "e poi", "Pagare;Inviare il rapporto;Pubblicare i risultati"),
                 ("Lesen in Berlin", "und dann", "Bezahlen;Den Bericht senden;Die Ergebnisse veröffentlichen"), ("Czytać w Łodzi", "i potem", "Zapłacić;Wysłać raport;Opublikować wyniki"),
                 ("Читать в Москве", "и затем", "Заплатить;Отправить отчёт;Опубликовать результаты"), ("Читати в Києві", "і та потім", "Сплатити;Надіслати звіт;Опублікувати результати"))
        for plain, joints, acts in table:
            self.assertEqual(scan_log.approval_advice(plain), "", plain)
            for act in acts.split(";"):
                for sign in (*signs, *(f" {joint} " for joint in joints.split())):
                    for step in (plain + sign + act, act + sign + plain, plain + sign + plain + sign + act, (plain + sign + act).upper()):
                        self.assertTrue(scan_log.needs_approval(step) or scan_log.approval_advice(step), step)
        self.check_steps(quiet=("Read the letters. Compare the names", "Read the letters and compare the names", "Search the index for Rosa Mill"), hint=("Search for Ava Ring", "Search the index for Rosa Mill Ring her"))

    def test_round_2_fault_3_objects_and_places_are_no_acts(self):
        self.check_steps(quiet=("Ler nascimentos de Senden", "Leer el acta de Senden", "Lire le registre de Senden", "Apri il registro di Senden", "READ BIRTHS IN SENDEN", "Ordina per data di nascita"),
                         hint=("Note names and contact details", "Read the name and contact details", "Compare names and email addresses", "Sort by name and order number", "Draft a letter and email template",
                               "Note names and contact details from page 2", "Note names and contact information", "Note names and email addresses from the record", "Note names and contact details for both parents",
                               "ZAHLEN SORTIEREN", "Ordina le copie locali per data", "Ordina le foto per data, poi per nome", "Zahlen sortieren", "Otwórz księgę parafii Senden", "Прочитать, как они перешли реку", "Записати дату сплати мита", "Open the Senden register", "Das Kirchenbuch Senden lesen",
                               "Comparer les actes et régler le zoom"),
                         asks=("Note names and contact Ava", "Ler nascimentos de Senden e enviar a lista", "Leer el acta. Pagar la tasa", "Gebühren zahlen", "Записати дату і сплатити мито",
                               "Comparer les actes et régler la facture", "Ordina una copia per data", "Read names and order number 5 from the archive"))

    def test_fault_3_unknown_words_keep_the_reminder(self):
        self.check_steps(hint=("Show everyone her address", "Show her the results", "Show the parents the list", "Show the list to the user and Ava", "Read then Fax", "Make Ava a list", "Read the results to her sister",
                               "Przeczytaj list do archiwum", "Прочитать сестре письмо", "Read the book and hire a researcher", "Read the notes on example.org"),
                         quiet=("Show all planned rows", "Sort the scans by year", "Note the folio", "Draft the notes", "Compare the two entries", "Open the next image", "Read the letters and compare the names"))

    def test_fault_8_capital_place_is_no_verb(self):
        self.check_steps(quiet=("Read births in SENDEN", "Read births in Senden", "Read births in Mill, then read deaths in Mill"), hint=("Read births in Mill, then deaths in Mill",), asks=("Ler em Pagar e pagar", "Die Gebühr BEZAHLEN", "LER E PAGAR", "Gebühr Bezahlen"))

    def test_fault_9_sorting_is_no_order(self):
        self.check_steps(quiet=("Ordina per data", "Ordina le foto per data", "Order the scans by number"), asks=("Ordina una copia", "Ordina una copia e leggi per data"))

    def test_fault_11_act_in_a_later_part(self):
        self.check_steps(asks=("Читати і Сплатити", "Read and pay", "Read the book, then pay the fee", "Read the book\nUpload it", "Read the letters and mail the form", "Leer y pagar"),
                         hint=("Read the letters and mail", "Draft the request and ask the user to send it", "Update the tree"), quiet=("Read the letters and sort the notes",))

    def test_fault_12_verbs_for_paying(self):
        self.check_steps(asks=("Сплатити", "Платити збір", "Уплатить сбор", "Платить сбор", "Оплачивать сбор", "Liquidar a taxa", "Abonar la tasa", "Régler les frais", "Versare la tassa", "Die Gebühr überweisen", "Gebühr zahlen", "Uiścić opłatę", "Płacić opłatę",
                               "Kupować kopię", "Купувати копію", "Покупать копию", "Переслать письмо", "Публиковать дерево"),
                         hint=("Die Zahlen vergleichen", "Schreiben lesen", "Найти, когда дочери вышли замуж"))

    def test_long_steps_are_fast(self):
        """Q2158, Q2159"""
        start = time.process_time()
        for text in ("enviar ", "ao utilizador ", "o resumo ", "a", "schreiben ", "de la ", "to the user ", "show ", "ins log ", "a_", "ask which ", "make a b c "):
            for lead in ("", "Enviar ", "Show ", "Pedir ao utilizador ", "Read "):
                scan_log.needs_approval(lead + text * 20000)
                scan_log.approval_advice(lead + text * 20000)
        self.assertLess(time.process_time() - start, 20)


class TestNextImage(Log):
    def test_pages_of_a_contact_sheet(self):
        """Q2154"""
        self.save("0007-0012", "0007", status="triaged")
        self.save("0060", "0007", "--year", 1858, status="triaged")
        self.save("0007", "0008")
        for image, then in (("0008", "0009"), ("0009", "0010")):
            self.assertEqual(self.save(image)[0], f"Next image filled in: {then}\n")
        for image in range(10, 61):
            self.save(f"{image:04d}")
        self.assertEqual(self.last_next(), "0061")

    def test_opened_image_still_asks(self):
        """Q2154"""
        for status in ("read", "partial", "blocked"):
            self.log.unlink(missing_ok=True)
            self.save("0007-0012", "0009", status="triaged")
            self.save("0009", "0007", status=status)
            self.save("0007", "0008")
            self.asks_for_next("0008")

    def test_first_page_after_a_date_search(self):
        """Q2155"""
        self.save(120, 40, "--year", 1858, status="triaged")
        self.asks_for_next(41)
        self.asks_for_next(40, status="triaged")
        self.asks_for_next(40, None, "--year", 1848, status="triaged")
        self.assertEqual(self.save(40, None, "--year", 1848)[0], "Next image filled in: 41\n")
        self.save(41)
        self.assertEqual(self.last_next(), "42")

    def test_date_search_beside_the_page(self):
        """Q2155, fault 14: the page before a dated one can lead up or down, the page after it leads up."""
        self.save(41, 40, "--year", 1858, status="triaged")
        self.asks_for_next(40)
        self.log.unlink()
        self.save(1, 2, "--year", 1858, status="triaged")
        self.assertEqual(self.save(2)[0], "Next image filled in: 3\n")

    def test_fault_15_reopened_image_returns_to_a_triaged_page(self):
        self.save("1-2", 1, status="triaged")
        self.save(1, 2, status="blocked")
        self.assertEqual(self.save(1)[0], "Next image filled in: 2\n")
        self.log.unlink()
        self.save(1, 2, status="blocked")
        self.save(2, 1)
        self.asks_for_next(1)  # Page 2 is read, so nothing tells where to go on.

    def test_fault_1_pause_hides_the_step_of_an_earlier_entry(self):
        self.save(2, "Call Ava (living) at 555-0101")
        self.save(1, "pause")
        self.assertEqual(set(self.resume()[0]), {"last", "pending"})
        self.save(1, 2)  # Without a pause, the reading leads to that step, as before.
        self.assertEqual(self.resume()[0]["next_step"], "Call Ava (living) at 555-0101")

    def test_act_with_a_time_word_is_no_pause(self):
        self.save(1, "Pay tomorrow")
        self.assertNotIn("next_unlogged", self.resume()[0])

    def test_after_a_pause(self):
        """Q2156"""
        self.save("0012", "0013")
        self.save("0013", "stop for today", status="blocked")
        self.assertEqual(self.resume()[0]["next_unlogged"], "0014")
        self.asks_for_next("0015")
        self.asks_for_next("0011")
        self.assertEqual(self.save("0014")[0], "Next image filled in: 0015\n")
        for step in ("pause", "continue tomorrow", "parar por hoje", "morgen weiter", "przerwa", "завтра", "demain"):
            self.log.unlink()
            self.save("0013", step)
            self.assertEqual(self.resume()[0]["next_unlogged"], "0014", step)

    def test_other_words_are_no_pause(self):
        """Q2156"""
        for step in ("end of book", "search finished", "folio 5", "end of book, then book 4", "open the next book", "konec", "dalej tom IV", "Review", "next image", "Ask the archive"):
            self.log.unlink(missing_ok=True)
            self.save(12, 13)
            self.save(13, step)
            self.assertNotIn("next_unlogged", self.resume()[0], step)
            self.asks_for_next(14)
        for images in ((15, 14, 13), ):  # A review from the last image to the first.
            self.log.unlink()
            for image in images:
                self.save(image, image - 1)
            self.save(13, "stop for today")
            self.assertNotIn("next_unlogged", self.resume()[0])
            self.asks_for_next(12)
        self.save(12, "pause", "--stop-after", 2, "--then", "Report")
        self.assertNotIn("next_unlogged", self.resume()[0])

    def test_blocked_image_that_opens_later(self):
        """Q2157"""
        for image in range(1, 42):
            self.save(image, image + 1, status="blocked" if image in (6, 9) else "read")
        self.asks_for_next(50)
        self.asks_for_next(5)
        for image in (6, 9):
            self.assertEqual(self.save(image)[0], "Next image filled in: 42\n")
        self.assertEqual(self.save(42)[0], "Next image filled in: 43\n")
        self.save(6, "stop for today")
        self.assertEqual(self.resume()[0]["next_unlogged"], "43")

    def test_triaged_image_is_not_opened_again(self):
        """Q2157: a jump inside a contact sheet would leave out pages without a word."""
        self.save("001-012", "013", status="triaged")
        self.asks_for_next("005")

    def test_random_logs(self):
        """Q2154 to Q2157: a filled-in image was never opened before."""
        source, filled = random.Random(23), 0
        for _ in range(1500):
            rows, at = [], source.randint(1, 15)
            for _ in range(source.randint(1, 10)):
                status = source.choice(("read", "read", "read", "partial", "blocked", "triaged"))
                then = scan_log.next_image(rows, str(at), status)
                if then:
                    filled += 1
                    self.assertNotIn(then, [row["image"] for row in rows if row["status"] != "triaged"] + [str(at)])
                step = then or source.choice((str(at + 1), str(max(1, at - 1)), str(at + 5), "stop for today", "end of book"))
                rows.append({"image": str(at), "status": status, "next": step})
                at = int(step) if step.isdigit() and source.random() < 0.8 else source.randint(1, 20)
        self.assertGreater(filled, 1000)


class TestStopPoint(Log):
    def test_sheet_before_the_limit(self):
        """Q2153"""
        self.save("0001-0030", "0005", status="triaged")
        self.save("0090", "0005", "--year", 1858, status="triaged")
        self.assertIn("39 images left", self.save("0005", "0006", "--stop-after", 40, "--then", "Report")[0])
        for number in range(6, 44):
            self.assertIn(f"{44 - number} image{'s' if number < 43 else ''} left", self.save(f"{number:04d}", f"{number + 1:04d}")[0])
            self.assertEqual(self.resume()[0].get("stop_point_left"), 44 - number)
        self.assertEqual(json.loads(self.run_log("--list-units")[1])["units"][0]["stop_point"], {"after": 40, "logged": 39, "reached": False})
        err = self.save("0044", "0045")[1]
        self.assertIn("Stop point reached: 40 images logged, limit 40. 5 more were only triaged before the limit was set and do not count. Do this now: Report\n", err)
        found = self.resume()[0]
        self.assertEqual(found["stop_point_images"], {"read": 40, "pending": 0, "triaged_before": 5})
        self.assertEqual(found["pending"], {"0001 to 0004": "triaged"})

    def test_images_that_count_as_before(self):
        """Q2153"""
        self.save(1, 2, "--stop-after", 3, "--then", "Report", status="blocked")
        self.assertIn("1 image left", self.save(2, 3)[0])
        self.assertIn("3 images logged, limit 3. Of these, 2 are read and 1 pending: 1 (blocked).", self.save(3, 4)[1])
        self.assertIn("The limit counts all images of this unit logged so far.", self.save(3, 4, "--stop-after", 3, "--then", "Report")[1])
        self.assertIn("2 images left", self.save("001-010", "011", "--stop-after", 12, "--then", "Report", unit="Sheet", status="triaged")[0])
        self.assertIn("20 images logged, limit 12", self.save("011-020", "021", unit="Sheet", status="triaged")[1])

    def test_open_images_named_at_the_stop_point(self):
        """Q2153: the message names those that the limit counts."""
        self.save("001-009", "003", status="triaged")
        self.save("003", "004", "--stop-after", 2, "--then", "Report", status="partial")
        err = self.save("004", "005")[1]
        self.assertIn("Of these, 1 are read and 1 pending: 003 (partial). 7 more were only triaged", err)

    def plan(self, *states, name="Rosa Example"):
        rows = "".join(f"| | (link to {name}) | Mother | none | Eva | act 5 | {state} |\n" for state in states)
        (self.root / "online-changes.md").write_text(f"- Tree: Mill\n\n| Time | Profile link | Field | Old value | New value | Source | State |\n|---|---|---|---|---|---|---|\n{rows}", encoding="utf-8")

    def test_fault_13_advice_for_a_new_limit(self):
        err = self.save(1, 2, "--stop-after", 1, "--then", "Report", status="triaged")[1]
        self.assertIn("For 1 more, use --stop-after 1.", err)
        self.assertIn("Stop point reached", self.save(2, 3, "--stop-after", 1, "--then", "Report", status="triaged")[1])
        err = self.save(3, 4, "--stop-after", 1, "--then", "Report", status="read")[1]
        self.assertIn("For 1 more, use --stop-after 2.", err)  # A page that is read counts on.
        self.assertIn("Stop point reached", self.save(4, 5, "--stop-after", 2, "--then", "Report")[1])

    def test_planned_rows(self):
        """Q2164"""
        one = "online-changes.md has 1 planned row: show it and ask once.\n"
        self.plan("approved 29 Dec 2026", "planned", "read back")
        self.assertNotIn("online-changes", "".join(self.save(1, 2, "--stop-after", 2, "--then", "Report")))
        self.assertNotIn("online-changes", self.resume()[1])
        err = self.save(2, 3)[1]
        self.assertTrue(err.endswith(one), err)
        self.assertNotIn("Rosa", err)
        self.assertTrue(self.resume()[1].endswith(one))
        self.assertTrue(self.save(3, "search finished", "--then", "done")[1].endswith(one))
        self.assertTrue(self.resume()[1].endswith(one))
        self.assertIn(one, self.save(1, "end of book", unit="No limit")[1])
        self.assertEqual(self.resume(unit="No limit")[1], one)
        self.plan("planned", "Planned", "**planned**")
        self.assertIn("has 3 planned rows: show them and ask once.", self.save(1, "end of book")[1])

    def test_no_planned_row(self):
        """Q2164"""
        self.assertNotIn("online-changes", self.save(1, "end of book")[1])
        self.plan("approved 29 Dec 2026", "refused", "saved", "read back", "planned 2 May, approved 3 May", "unplanned")
        self.assertNotIn("online-changes", self.save(1, "end of book")[1])
        text = "The rows are planned.\n\n```\n| a | planned |\n```\n<!-- | a | planned | -->\n| planned | refused |\n"
        (self.root / "online-changes.md").write_text(text, encoding="utf-8")
        self.assertEqual(scan_log.planned_note(self.root), "")


class TestNotes(Log):
    def test_year_in_the_notes(self):
        """Q2160"""
        self.save(120, 121, "--year", 1858, status="triaged", note="only the date")
        self.save(121, 122, "--year", 1858, status="triaged", note="only the date")
        self.save(122, 123, "--year", 1859, status="triaged", note="only the date")
        self.save(123, 124, "--year", "unknown", status="triaged", note="only the date")
        self.save(124, 125, status="triaged", note="only the date")
        self.assertEqual(self.notes(), ["120 to 121 | triaged | 1858 | only the date (2 images)", "122 | triaged | 1859 | only the date", "123 to 124 | triaged | only the date (2 images)"])

    def test_withdrawn_year_is_marked(self):
        """Q2160: a wrong year must not stand there as a plain fact."""
        self.save(5, 6, "--year", 1858)
        self.save(6, 7, "--year", 1858)
        self.save(5, 7, "--year", "unknown")
        self.assertEqual(self.notes(), ["5 | read | 1858 | none (see also the later entry)", "6 | read | 1858 | none", "5 | read | none"])

    def test_fault_4_corrected_year_stays_in_the_notes(self):
        self.save(1, 2, "--year", 1820, "--stop-after", 1, "--then", "Report")
        self.save(1, 2, "--year", 1821, "--then", "done")
        self.assertEqual(self.notes(), ["1 | read | 1820 | none (see also the later entry)", "1 | read | 1821 | none"])
        self.save(1, 2, "--then", "done")  # The same note without a year tells nothing new.
        self.assertEqual(len(self.notes()), 2)

    def test_note_that_looks_like_a_year(self):
        self.save(1, 2, note="1814 | x")
        self.save(2, 3, "--year", 1814, note="x")
        self.assertEqual(len(self.notes()), 2)

    def test_fault_5_label_like_a_range(self):
        self.save(1, 2, status="blocked")
        self.save(2, 3, status="blocked")
        self.assertEqual(self.resume()[0]["pending"], {"1 to 2": "blocked"})
        self.save("1 to 2", 3, status="partial")
        self.assertEqual(self.resume()[0]["pending"], {"1": "blocked", "2": "blocked", "1 to 2": "partial"})

    def test_fault_7_act_number_is_no_folio(self):
        self.save(1, 2, status="partial", note="f. 3 - act 4")
        self.save("2-3", 2, status="partial", note="f. 7-8")
        self.save(2, 3, note="f. 7")
        for label in ("f. 4", "f. 7"):  # Image 2 of the group is read.
            self.assertEqual(self.save(label, 3)[1], "", label)
        self.assertIn("Image 1 is still open", self.save("f. 3", 3)[1])
        self.save(5, 6, status="partial", note="f. 9v - f. 10r")
        self.assertIn("Image 5 is still open", self.save("f. 10r", 6)[1])

    def test_open_images_of_all_books(self):
        """Q2161"""
        self.save("0006", "0007", status="blocked", note="no picture")
        self.save("0007", "0008", status="partial", note="f. 3, torn")
        self.save("0008", "0009", status="partial", note="f. 4, dark")
        self.save("0009", "0010")
        self.save("0007", "0010", note="f. 3, no match")
        self.save("0010-0012", "0013", status="triaged")
        self.save(1, 2, unit="Finished")
        self.save("001-003", "004", unit="Sheet", status="skipped", note="index")
        self.save("002", "004", unit="Sheet")
        code, out, err = self.run_log("--list-units", "--list-notes", "--open")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, f"{UNIT}:\n0006 | blocked | no picture\n0008 | partial | f. 4, dark\n\nSheet:\n001 | skipped | index\n003 | skipped | index\n")
        self.assertIn("3 images were only triaged and are not in this list.", err)
        self.assertIn("Notes can hold private details.", err)
        self.assertEqual(self.notes("--open"), ["0006 | blocked | no picture", "0008 | partial | f. 4, dark"])
        self.assertEqual(self.run_log("--unit", "Finished", "--resume", "--list-notes", "--open")[1], "No image has partial, unreadable, blocked or skipped as its last status.\n")

    def test_open_needs_the_list_of_notes(self):
        """Q2161"""
        self.save(1, 2)
        for args in (("--list-units", "--open"), ("--list-units", "--list-notes"), ("--unit", UNIT, "--resume", "--open"), ("--list-units", "--list-notes", "--open", "--since", "2026-05-02")):
            self.assertEqual(self.run_log(*args)[0], 2, args)
        self.assertEqual(self.run_log("--list-units", "--list-notes", "--since", "2026-05-02")[1], f"{UNIT}:\n1 | read | none\n")

    def test_neighbours_in_one_range(self):
        """Q2169"""
        self.save("0001-0030", "0001", status="triaged")
        self.assertEqual(self.resume()[0]["pending"], {"0001-0030": "triaged"})
        for image, status in (("0001", "read"), ("0005", "blocked"), ("0006", "read"), ("0029", "read")):
            self.save(image, "0031", status=status)
        found = self.resume()[0]["pending"]
        self.assertEqual(found, {"0002 to 0004": "triaged", "0005": "blocked", "0007 to 0028": "triaged", "0030": "triaged"})
        for image in ("9", "10", "012", "14v"):
            self.save(image, "x", status="partial", unit="Other")
        self.assertEqual(self.resume(unit="Other")[0]["pending"], {"9 to 10": "partial", "012": "partial", "14v": "partial"})
        summary = self.resume("--range", "0001", "0030", "--summary")[0]
        self.assertEqual((summary["read"], summary["pending"]), (3, 27))

    def test_page_read_in_the_paper_book(self):
        """Q2163"""
        self.save("0007", "0008", note="f. 3, no match")
        self.save("0008", "0009", status="partial", note="f. 4, act 12: margin torn")
        self.save("0009", "0010", status="blocked", note="fl. 4v-5r, dark")
        for folio, image, status in (("f. 4", "0008", "partial"), ("4v", "0009", "blocked"), ("fólio 5 r", "0009", "blocked")):
            err = self.save(folio, "0010")[1]
            self.assertIn(f"Image {image} is still open ({status}) and its note names {folio}. If it is the same page, log the result under {image}.\n", err)
            self.assertNotIn("still open", self.save(folio, "0010")[1])

    def test_folio_without_an_open_image(self):
        """Q2163"""
        self.save("0007", "0008", note="f. 3, no match")
        self.save("0008", "0009", status="partial", note="act 4, house 5, goes on at f. 41, see f. 6")
        self.save("0009", "0010", status="partial", note="f. 8v, torn")
        self.save("0009", "0010", note="f. 8v, no match")
        for label in ("f. 3", "f. 4", "f. 5", "f. 6", "f. 8v", "p. 41", "4r", "cover"):
            self.assertEqual(self.save(label, "0010")[1], "", label)


@unittest.skipUnless(Image, "Pillow is not installed")
class TestMontage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.scans, self.out = Path(folder.name) / "scans", Path(folder.name) / "out"
        self.scans.mkdir()

    def fill(self, *numbers):
        for number in numbers:
            Image.new("L", (1100, 90), 200).save(self.scans / f"f_{number:04d}.jpg")

    def build(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = scan_montage.main([str(self.scans), "--out", str(self.out), "--box", "0,0,1,0.5", *extra])
        return code, out.getvalue(), err.getvalue()

    def test_sheet_without_a_bad_page(self):
        """Q2162"""
        self.fill(*range(3, 13))
        (self.scans / "f_0006.jpg").write_bytes(b"<!DOCTYPE html><html><body>Please sign in</body></html>")
        code, out, err = self.build()
        self.assertEqual(code, 1, err)
        self.assertEqual(len(out.splitlines()), 1)
        self.assertIn("0003-0005, 0007-0012", err)
        self.assertIn("Left out of the sheets, so not triaged: 0006 (a web page, such as a login or error page).", err)
        self.assertIn("Frames: 9; sheets: 1\n", err)
        with Image.open(out.strip()) as sheet:
            self.assertEqual(sheet.height % 9, 0)

    def test_several_bad_pages(self):
        """Q2162"""
        self.fill(1, 2, 3, 4, 5, 6)
        (self.scans / "f_0002.jpg").write_bytes(b"")
        whole = (self.scans / "f_0004.jpg").read_bytes()
        (self.scans / "f_0004.jpg").write_bytes(whole[:-len(whole) // 3])
        (self.scans / "f_0005.jpg").write_bytes(b'{"error": "session has ended"}')
        code, _, err = self.build()
        self.assertEqual(code, 1)
        self.assertIn("0002 (an empty file), 0004 (a file that stopped downloading early), 0005 (no image)", err)

    def test_fault_6_unusual_format_that_opens(self):
        self.fill(1)
        Image.new("L", (1100, 90), 60).save(self.scans / "f_0002.jpg", format="PCX")
        self.assertEqual(self.build()[::2], (0, "Frames: 2; sheets: 1\n"))

    def test_fault_10_broken_image_leaves_the_good_ones(self):
        good = io.BytesIO()
        Image.effect_noise((1100, 90), 50).save(good, format="PNG")
        broken = bytearray(good.getvalue())
        at = broken.index(b"IDAT")
        broken[at + 4:at + 12] = bytes(8)
        for number in range(1, 8):
            (self.scans / f"f_{number:04d}.png").write_bytes(broken if number in (2, 5) else good.getvalue())
        code, out, err = self.build("--per-sheet", "3")
        self.assertEqual((code, [Path(line).name for line in out.splitlines()]), (1, ["strip-0001-0004.jpg", "strip-0006-0007.jpg"]))
        self.assertIn("Left out of the sheets, so not triaged: 0002 (a broken image), 0005 (a broken image).", err)
        self.assertIn("one save each: 0001, 0003-0004\n", err)
        self.assertIn("Frames: 5; sheets: 2\n", err)
        for number in (1, 3, 4, 6, 7):
            (self.scans / f"f_{number:04d}.png").unlink()
        self.assertEqual(self.build("--prefix", "b-")[:2], (2, ""))

    def fill_broken(self, good, broken):
        whole = io.BytesIO()
        Image.effect_noise((1100, 90), 50).save(whole, format="PNG")
        bad = bytearray(whole.getvalue())
        at = bad.index(b"IDAT")
        bad[at + 4:at + 12] = bytes(8)
        for number in (*good, *broken):
            (self.scans / f"f_{number:04d}.png").write_bytes(bad if number in broken else whole.getvalue())

    def test_round_2_fault_2_names_each_missing_frame(self):
        self.fill_broken((1,), (2,))
        Image.new("L", (2, 2), 200).save(self.scans / "f_0003.png")
        code, out, err = self.build("--box", "0,0,1,0.2", "--per-sheet", "1")
        self.assertEqual((code, [Path(line).name for line in out.splitlines()]), (2, ["strip-0001-0001.jpg"]))
        self.assertIn("Left out of the sheets, so not triaged: 0002 (a broken image).", err)
        self.assertIn("0003", err)
        (self.scans / "f_0002.png").unlink()
        self.assertNotIn("Left out", self.build("--box", "0,0,1,0.2", "--per-sheet", "1", "--prefix", "b-")[2])

    def test_round_3_missing_page_is_named_when_a_crop_stops_the_run(self):
        Image.new("L", (100, 120), 200).save(self.scans / "f_0001.png")
        Image.new("L", (2, 2), 200).save(self.scans / "f_0003.png")
        code, _, err = self.build("--box", "0,0,1,0.2", "--per-sheet", "1")
        self.assertEqual(code, 2)
        self.assertEqual(err.count("Missing in range: 2."), 1, err)
        Image.new("L", (100, 120), 200).save(self.scans / "f_0002.png")
        self.assertNotIn("Missing", self.build("--box", "0,0,1,0.2", "--per-sheet", "1", "--prefix", "b-")[2])

    def test_round_2_fault_4_checks_each_frame_once(self):
        self.fill_broken((41,), range(1, 41))
        with mock.patch.object(scan_montage, "strip_size", wraps=scan_montage.strip_size) as sizes, mock.patch.object(scan_montage, "make_strip", wraps=scan_montage.make_strip) as strips:
            code, out, err = self.build()
        self.assertEqual((code, len(out.splitlines())), (1, 1), err)
        self.assertLessEqual(sizes.call_count, 41)
        self.assertEqual(strips.call_count, 41)
        self.assertIn("Frames: 1; sheets: 1\n", err)

    def test_fault_10_pdf_among_good_scans(self):
        self.fill(1, 3)
        (self.scans / "f_0002.jpg").write_bytes(b"%PDF-1.4 an example of a file")
        code, out, err = self.build()
        self.assertEqual((code, len(out.splitlines())), (1, 1))
        self.assertIn("0002 (a PDF or HEIC file. Save it as JPEG or PNG).", err)

    def test_good_scans_say_nothing(self):
        """Q2162"""
        self.fill(1, 2, 3)
        last = self.scans / "f_0003.jpg"
        last.write_bytes(last.read_bytes()[:-2] + b"\1" * 300)  # It lacks the end mark alone and opens.
        code, _, err = self.build()
        self.assertEqual((code, err), (0, "Frames: 3; sheets: 1\n"))

    def test_folder_without_a_good_scan(self):
        """Q2162"""
        (self.scans / "f_0001.jpg").write_bytes(b"<html>Sign in</html>")
        code, out, err = self.build()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("web page", err)
        self.assertFalse(list(self.out.glob("*.jpg")))

    def test_blocked_download(self):
        """Q2162: one sheet of login pages between good ones stops the run."""
        self.fill(*range(1, 37))
        for number in range(13, 20):
            (self.scans / f"f_{number:04d}.jpg").write_bytes(b"<html>Sign in</html>")
        code, out, err = self.build()
        self.assertEqual((code, out), (2, ""))
        self.assertIn("7 of 12 frames from 0013 to 0024 are web pages", err)
        self.assertIn("resume with --first 13\n", err)
        self.fill(19)
        code, out, err = self.build()
        self.assertEqual((code, len(out.splitlines())), (1, 3), err)
        self.assertIn("Frames: 30; sheets: 3\n", err)


if __name__ == "__main__":
    unittest.main()
