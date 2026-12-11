"""Business and revision contract for 门牌解释留单."""
from domain import readbacks
from runtime.errors import BusinessError
from tests.support import BusinessCase


class ReadbacksTests(BusinessCase):
    kind = 'readbacks'

    def test_seeded_record_applies_domain_rules(self):
        row = readbacks.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(row["status"], "current")
        self.assertEqual(row["revision"], 1)
        for field, expected in {'delivery_form': '北埠 鲤鱼巷32号', 'usage': 'public'}.items():
            self.assertEqual(row[field], expected, field)

    def test_dirty_input_domain_branch(self):
        with self.assertRaises(BusinessError) as failure:
            readbacks.apply(self.conn, {**self.payload, **{'house_no': 33}, "ref": "dirty"}, "operator")
        self.assertEqual(failure.exception.code, "domain_rejection")
        self.assertIsNone(readbacks.current(self.conn, "dirty"))

    def test_rejects_field_of_wrong_type(self):
        payload = {**self.payload, "ref": "wrong-type", 'house_no': None}
        with self.assertRaises(BusinessError) as failure:
            readbacks.apply(self.conn, payload, "operator")
        self.assertEqual(failure.exception.status, 400)
        self.assertIsNone(readbacks.current(self.conn, "wrong-type"))

    def test_stale_editor_does_not_replace_current_revision(self):
        with self.assertRaises(BusinessError) as failure:
            readbacks.apply(self.conn, self.payload, "operator")
        self.assertEqual(failure.exception.code, "stale_revision")
        self.assertEqual(readbacks.current(self.conn, self.payload["ref"])["revision"], 1)

    def test_revision_chain_retains_source_and_paginates(self):
        ref = self.payload["ref"]
        row = readbacks.apply(self.conn, {**self.payload, "expected_revision": 1, "source": "proof review"}, "operator")
        self.assertEqual((row["revision"], row["prior"], row["source"]), (2, 1, "proof review"))
        history = readbacks.history(self.conn, {"ref": ref, "before_revision": 2, "limit": 1}, "operator")
        self.assertEqual([previous["revision"] for previous in history["revisions"]], [1])
        entries = readbacks.available(self.conn, {"limit": 1}, "viewer")
        self.assertEqual(entries["after"], ref)
        self.assertFalse(readbacks.available(self.conn, {"after": ref}, "viewer")["entries"])

    def test_withdrawal_closes_reference_and_erases_public_fields(self):
        ref = self.payload["ref"]
        result = readbacks.withdraw(self.conn, {"ref": ref, "expected_revision": 1, "reason": "source withdrawn"}, "admin")
        self.assertEqual(result["revision"], 2)
        self.assertEqual(readbacks.inspect(self.conn, {"ref": ref}, "viewer")["status"], "unavailable")
        self.assertEqual(readbacks.available(self.conn, {}, "viewer")["entries"], [])
        with self.assertRaises(BusinessError) as failure:
            readbacks.apply(self.conn, {**self.payload, "expected_revision": 2}, "operator")
        self.assertEqual(failure.exception.code, "withdrawn")

    def test_stale_parent_hides_derived_record(self):
        from domain import editions
        reference = self.payload['editions']
        editions.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "field correction"}, "admin")
        inspected = readbacks.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(inspected, {"ref": self.payload["ref"], "revision": 1, "status": "unavailable"})
        self.assertEqual(readbacks.available(self.conn, {}, "viewer")["entries"], [])

    def test_live_domain_outcome(self):
        from domain import civic_address

        result = civic_address.interpret(self.conn, {'utterance': '请问鱼仔巷三十二号', 'as_of': '2026-12-10'}, "viewer")
        for field, expected in {'status': 'resolved', 'address': '北埠 鲤鱼巷32号', 'edition': 7}.items():
            self.assertEqual(result[field], expected, field)

    def test_live_dirty_request(self):
        from domain import civic_address

        result = civic_address.interpret(self.conn, {'utterance': '鱼仔巷三十三号', 'as_of': '2026-12-10'}, "viewer")
        for field, expected in {'status': 'clarify', 'reason': 'no_term_or_number_match'}.items():
            self.assertEqual(result[field], expected, field)

    def test_source_change_for_live_command(self):
        from domain import civic_address
        from domain.seed import MODULES, samples

        first_name = next(iter(MODULES))
        source = MODULES[first_name]
        reference = samples()[first_name]["ref"]
        source.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "retracted"}, "admin")
        result = civic_address.interpret(self.conn, {'utterance': '请问鱼仔巷三十二号', 'as_of': '2026-12-10'}, "viewer")
        self.assertNotEqual(result, {'status': 'resolved', 'address': '北埠 鲤鱼巷32号', 'edition': 7})
        self.assertNotEqual(result['status'], 'resolved')

    def test_homonymous_name_needs_a_ward_after_prior_edition(self):
        from domain import aliases, civic_address, districts, roads
        from domain.seed import samples
        source = samples()
        districts.apply(self.conn, {**source['districts'],'ref':'d-west','ward':'西埠'}, 'admin')
        roads.apply(self.conn, {**source['roads'],'ref':'road-west','districts':'d-west'}, 'operator')
        aliases.apply(self.conn, {**source['aliases'],'ref':'a-west','roads':'road-west'}, 'operator')
        civic_address.commit_edition(self.conn, {**source['editions'],'ref':'e8','edition':8,'effective':'2026-12-11'}, 'admin')
        body = {'utterance':'鱼仔巷32号','as_of':'2026-12-10'}
        existing = civic_address.interpret(self.conn,body,'viewer')
        self.assertEqual((existing['edition'],existing['status']), (7,'resolved'))
        upcoming = {**body,'as_of':'2026-12-11'}
        self.assertEqual(civic_address.interpret(self.conn,upcoming,'viewer')['reason'], 'homonymous_street')
        self.assertEqual(civic_address.interpret(self.conn,{**upcoming,'ward':'西埠'},'viewer')['address'], '西埠 鲤鱼巷32号')

    def test_withdrawn_word_cannot_hide_behind_a_historical_version(self):
        from domain import aliases, civic_address
        aliases.withdraw(self.conn, {'ref':'a-carp','expected_revision':1,'reason':'登记照片误读'}, 'admin')
        answer = civic_address.interpret(self.conn, {'utterance':'鱼仔巷32号','as_of':'2026-12-10'},'viewer')
        self.assertEqual(answer, {'status':'clarify','reason':'no_term_or_number_match','edition':7})
