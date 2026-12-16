from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class HrNovelty(models.Model):
	_inherit = 'hr.novelty'

	motivo_nomina_id = fields.Many2one(
		'hr.contract.completion.withdrawal_reason', 'Motivo Nomina', tracking=True)
	reason_talent_id = fields.Many2one(
		'hr.contract.completion.withdrawal_reason', 'Motivo Nomina', tracking=True)
	contract_terminated_id = fields.Many2one(
		'hr.contract.completion', 'Contract Completion', tracking=True)

	def _create_record(self):
		if self.subtype_id.id == self.env.ref('hr_novelty.novelty_subtype_TERM_CONTR').id:
			message = self.create_contract_completion()
			if message and self.message_follower_ids:
				self.message_post(
					body=message,
					partner_ids=self.message_follower_ids.mapped('partner_id').ids
				)
		return super(HrNovelty, self)._create_record()



	def create_contract_completion(self):
		hr_contract_rec = self.env['hr.payslip'].get_contract(
			self.employee_id, self.start_date.replace(hour=0, minute=00).replace(day=1), self.start_date.replace(hour=0, minute=00))
		if not hr_contract_rec:
			raise ValidationError(_(
				"The employee don't have contract available"))
		else:
			contract = self.env['hr.contract.completion'].create({
				'employee_id': self.employee_id.id,
				'date': self.start_date.replace(hour=0, minute=00),
				'unjustified': self.event_id.unjustified,
				'transfer_employee': self.event_id.transfer_employee,
				'state': 'draft',
				'novelty_id': self.id,
				'contract_id': hr_contract_rec[0]
			})
			self.contract_terminated_id = contract.id
		return _("A new Contract Completion '%s' has been created") % (contract.reference or "Unnamed")
