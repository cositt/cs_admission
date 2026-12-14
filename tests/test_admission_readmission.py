from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestAdmissionReadmission(TransactionCase):
    """Ronda Salud (Nacho, 9-12-2026): a new admission of a resident who already exists links to
    the same record instead of failing on the unique DNI, whether the contact is picked or the
    data is typed by hand."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Reingreso Uno', 'vat': '12345678Z'})
        cls.resident = cls.env['cs.resident'].create({
            'name': 'Reingreso Uno', 'dni': '12345678Z', 'fecha_nacimiento': '1970-05-04',
            'partner_id': cls.partner.id, 'state': 'alta',
        })

    def _admission(self, **vals):
        base = {'full_name': 'Reingreso Uno', 'dni': '12345678Z', 'fecha_nacimiento': '1970-05-04'}
        return self.env['cs.admission.process'].create(dict(base, **vals))

    def _residents(self, dni='12345678Z'):
        return self.env['cs.resident'].with_context(active_test=False).search([('dni', '=', dni)])

    def test_typed_dni_links_to_existing_resident(self):
        admission = self._admission()
        admission._create_resident()
        self.assertEqual(admission.resident_id, self.resident)
        self.assertEqual(len(self._residents()), 1)
        self.assertEqual(self.resident.state, 'activo')

    def test_typed_dni_reuses_the_existing_contact(self):
        admission = self._admission()
        admission._create_resident()
        self.assertEqual(admission.patient_partner_id, self.partner)
        self.assertEqual(
            self.env['res.partner'].search_count([('vat', '=', '12345678Z')]), 1)

    def test_dni_with_spaces_and_lowercase_still_matches(self):
        admission = self._admission(dni='12.345.678-z')
        admission._create_resident()
        self.assertEqual(admission.resident_id, self.resident)
        self.assertEqual(self.resident.dni, '12345678Z')
        self.assertEqual(self.partner.vat, '12345678Z')

    def test_name_and_birth_date_match_when_dni_differs(self):
        admission = self._admission(dni='87654321X')
        admission._create_resident()
        self.assertEqual(admission.resident_id, self.resident)

    def test_same_name_other_birth_date_is_a_different_person(self):
        admission = self._admission(dni='87654321X', fecha_nacimiento='1980-01-01')
        admission._create_resident()
        self.assertNotEqual(admission.resident_id, self.resident)
        self.assertEqual(len(self._residents('87654321X')), 1)

    def test_picked_contact_still_works(self):
        admission = self._admission(patient_partner_id=self.partner.id)
        admission._create_resident()
        self.assertEqual(admission.resident_id, self.resident)

    def test_archived_resident_comes_back_active(self):
        self.resident.write({'active': False})
        admission = self._admission()
        admission._create_resident()
        self.assertEqual(admission.resident_id, self.resident)
        self.assertTrue(self.resident.active)
        self.assertEqual(self.resident.state, 'activo')

    def test_readmission_is_noted_in_the_chatter(self):
        admission = self._admission()
        admission._create_resident()
        self.assertIn('Reingreso', ' '.join(admission.message_ids.mapped('body')))

    def test_brand_new_patient_creates_a_resident(self):
        admission = self._admission(full_name='Nuevo Paciente', dni='11111111H',
                                    fecha_nacimiento='1990-02-02')
        admission._create_resident()
        self.assertNotEqual(admission.resident_id, self.resident)
        self.assertEqual(admission.resident_id.dni, '11111111H')

    def test_next_step_reactivates_a_discharged_resident_picked_by_contact(self):
        admission = self._admission(patient_partner_id=self.partner.id)
        admission._onchange_patient_partner_id()
        self.assertEqual(admission.resident_id, self.resident)
        admission.action_next_step()
        self.assertEqual(self.resident.state, 'activo')
        self.assertEqual(admission.state, 'rooming')

    def test_next_step_keeps_an_active_resident_untouched_in_state(self):
        self.resident.write({'state': 'activo'})
        admission = self._admission(patient_partner_id=self.partner.id)
        admission._onchange_patient_partner_id()
        admission.action_next_step()
        self.assertEqual(self.resident.state, 'activo')
