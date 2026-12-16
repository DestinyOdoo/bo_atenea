
import datetime
import calendar
from datetime import timedelta
from dateutil.relativedelta import relativedelta

from odoo import models, api, fields, _
import math


class HrEmployee(models.Model):
	_inherit = "hr.employee"

	total_remaining_approve_novelty = fields.Integer(
		'Total Remaining Approve Novelty',
		compute='_compute_total_remaining_approve_novelty')


	def _compute_total_remaining_approve_novelty(self):
		novelty_obj = self.env['hr.novelty']
		for record in self:
			record.total_remaining_approve_novelty = novelty_obj.search_count([
				('employee_id.parent_id', '=', record.id),
				('state', 'in', ['wait_comments', 'wait'])])


	def view_novelty_records(self):
		novelty_ids = self.env['hr.novelty'].search([
			('employee_id.parent_id', '=', self.id),
			('state', 'in', ['wait', 'wait_comments'])])
		return {
			'name': _('Novelty'),
			'view_type': 'form',
			'view_mode': 'tree,form',
			'res_model': 'hr.novelty',
			'domain': [('id', '=', novelty_ids.ids)],
			'type': 'ir.actions.act_window',
		}

	def round1(self, amount):
		if amount is None:
			return 0  # Return 0 if the amount is None
		try:
			return round(amount)
		except (TypeError, ValueError):
			return 0  # Return 0 if the amount is not a valid number


	def round100(self, amount):
		result = int(math.ceil(amount / 100.0)) * 100
		return result


	def round1000(self, amount):
		return round(amount, -3)


	def round2d(self, amount):
		return round(amount, 2)


	def get_novelties(self, date_to_payroll, event):
		"""Get novelty of current month and previous month approved."""
		event_id = self.env['hr.novelty.event'].search([('name', '=', event)])
		tz_name = self._context.get('tz') or self.env.user.tz or 'UTC'
		amount = 0
		if event_id:
			novelty_ids = self.env['hr.novelty'].search(
				[('employee_id', '=', self.id),
				 ('event_id', '=', event_id.id),
				 ('state', '=', 'approved')])
			date_from_payroll = datetime.date(
				date_to_payroll.year, date_to_payroll.month, 1)
			for novelty in novelty_ids:
				if event_id.subtype_id.name == 'Ocasional':
					if date_to_payroll and novelty.start_date:
						date_payroll = fields.Datetime.from_string(
							date_to_payroll)
						date_payroll = date_payroll.replace(hour=11, minute=59)
						start_date = fields.Datetime.from_string(
							novelty.start_date)
						date_from_payroll = fields.Datetime.from_string(
							date_from_payroll)
						if start_date <= date_payroll and \
								start_date >= date_from_payroll:
							if event_id.affectation == 'deduction':
								amount += (novelty.amount * -1)
							else:
								amount += novelty.amount
				elif event_id.subtype_id.name == 'Fija':
					if date_to_payroll and novelty.start_date and \
							novelty.end_date:
						date_payroll = fields.Datetime.from_string(
							date_to_payroll)
						start_date = fields.Datetime.from_string(
							novelty.start_date)
						end_date = fields.Datetime.from_string(
							novelty.end_date)
						if start_date <= date_payroll and \
								end_date >= date_payroll:
							if event_id.affectation == 'deduction':
								amount += (novelty.amount * -1)
							else:
								amount += novelty.amount
					elif date_to_payroll and novelty.start_date and not \
							novelty.end_date:
						date_payroll = fields.Datetime.from_string(
							date_to_payroll)
						start_date = fields.Datetime.from_string(
							novelty.start_date)
						if start_date <= date_payroll:
							if event_id.affectation == 'deduction':
								amount += (novelty.amount * -1)
							else:
								amount += novelty.amount
			return amount
		else:
			return 0.0


	def get_novelties_ct(self, date_to_payroll, event):
		"""Get novelty of current month and previous month approved."""
		event_id = self.env['hr.novelty.event'].search([('name', '=', event)])
		tz_name = self._context.get('tz') or self.env.user.tz or 'UTC'
		amount = 0
		if event_id:
			novelty_ids = self.env['hr.novelty'].search(
				[('employee_id', '=', self.id),
				 ('event_id', '=', event_id.id),
				 ('state', '=', 'approved')])
			date_from_payroll = datetime.date(
				date_to_payroll.year, date_to_payroll.month, 1)
			for novelty in novelty_ids:
				if event_id.subtype_id.name == 'Ocasional':
					if date_to_payroll and novelty.start_date:
						date_payroll = fields.Datetime.from_string(
							date_to_payroll)
						date_payroll = date_payroll.replace(hour=11, minute=59)
						start_date = fields.Datetime.from_string(
							novelty.start_date)
						date_from_payroll = fields.Datetime.from_string(
							date_from_payroll)
						if start_date <= date_payroll and \
								start_date >= date_from_payroll:
							if event_id.affectation == 'deduction':
								amount += (novelty.amount * -1)
							else:
								amount += novelty.amount
				elif event_id.subtype_id.name == 'Fija':
					if date_to_payroll and novelty.start_date and \
							novelty.end_date:
						date_payroll = fields.Datetime.from_string(
							date_to_payroll)
						start_date = fields.Datetime.from_string(
							novelty.start_date)
						end_date = fields.Datetime.from_string(
							novelty.end_date)
						diff = relativedelta(end_date, date_payroll)
						if (diff.months == None) or (diff.months <= 0):
							month = 1
						else:
							month = diff.months
						if end_date >= date_payroll:
							if event_id.affectation == 'deduction':
								amount += (novelty.amount * - month)
							else:
								amount += novelty.amount
					elif date_to_payroll and novelty.start_date and not \
							novelty.end_date:
						date_payroll = fields.Datetime.from_string(
							date_to_payroll)
						start_date = fields.Datetime.from_string(
							novelty.start_date)
						if start_date <= date_payroll:
							if event_id.affectation == 'deduction':
								amount += (novelty.amount * -1)
							else:
								amount += novelty.amount
			return amount
		else:
			return 0.0


	def get_acumulate_month_before(self, date, configuration):
		"""Function to fetch previous month acumulate."""
		conf_id = self.env['hr.conf.acumulated'].search(
			[('name', '=', configuration)])
		result = 0
		if date.month != 1:
			date1 = fields.Date.from_string(date)
			if conf_id:
				last_day_of_prev_month = date1.replace(
					day=1) - timedelta(days=1)
				start_day_of_prev_month = date1.replace(
					day=1) - timedelta(days=last_day_of_prev_month.day)
				payslips = self.env['hr.payslip'].search(
					[('date_from', '>=', start_day_of_prev_month),
					 ('date_to', '<=', last_day_of_prev_month),
					 ('employee_id', '=', self.id)])
				if not payslips:
					payslips = self.env['hr.payslip'].search(
						[('date_from', '<=', last_day_of_prev_month),
						 ('date_to', '<=', last_day_of_prev_month),
						 ('employee_id', '=', self.id)])
				acumulate_employee_ids = self.env[
					'hr.employee.acumulate'].search(
					[('employee_id', '=', self.id),
					 ('hr_rules_acumulate_id', '=', conf_id.id),
					 ('pay_slip_id', 'in', payslips.ids)
					 ])
				if acumulate_employee_ids:
					for acumulate in acumulate_employee_ids:
						result += acumulate.total_acumulate
		return result


	def get_year_accumulate(self, configuration):
		"""Function to fetch year accumulate."""
		conf_id = self.env['hr.conf.acumulated'].search(
			[('name', '=', configuration)])
		result = 0
		if conf_id:
			payslips = self.env['hr.payslip'].search(
				[('employee_id', '=', self.id)])
			accumulate_employee_ids = self.env['hr.employee.acumulate'].search(
				[('employee_id', '=', self.id),
				 ('hr_rules_acumulate_id', '=', conf_id.id),
				 ('pay_slip_id', 'in', payslips.ids)
				 ])
			for accumulate in accumulate_employee_ids:
				result += accumulate.total_acumulate
		return result


	def get_value_line_payslip_before(self, payslip, rules, month=12, year=0):
		"""Function to fetch year accumulate month before."""
		result = 0
		if payslip.date_from.month == 1:
			year = payslip.date_from.year - 1
			month = 12
		elif payslip.date_from.month == 7:
			year = payslip.date_from.year
			month = 6
		else:
			year = payslip.date_from.year
			month = payslip.date_from.month - 1
		date = payslip.date_from.replace(day=15, month=month, year=year)
		payslip = self.env['hr.payslip'].search([
			('employee_id', '=', self.id),
			('date_from', '<=', date),
			('date_to', '>=', date)
		])
		if payslip.line_ids:
			for line in payslip.line_ids:
				if line.salary_rule_id.name in (rules):
					result += line.total
		return result


	def get_average_paid_annual_or_wage(self, date, payslip, list_categ):
		"""Calculate the average paid annual or wage based on categories."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True

		# Validate input date
		try:
			date1 = fields.Date.from_string(date)
		except Exception as e:
			raise ValueError(f"Invalid date format: {date}. Error: {e}")

		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False

		# Calculate total worked days with fallback
		result_days = sum(payslip.worked_days_line_ids.mapped('number_of_days'))
		if not result_days:
			result_days = self._compute_worked_days_fallback(payslip)
		print("Calculated Worked Days:", result_days)

		if date1:
			start_of_year = date1.replace(month=1, day=1)
			end_of_last_month = date1.replace(day=1) - timedelta(days=1)

			# Fetch relevant payslips
			payslips = self.env['hr.payslip'].search([
				('date_from', '>=', start_of_year),
				('date_to', '<=', end_of_last_month),
				('employee_id', '=', self.id),
				('state', 'in', ('done', 'paid'))
			])

			# Accumulate salaries from previous payslips
			for p in payslips:
				for line in p.line_ids:
					if line.salary_rule_id.category_id.code in list_categ and \
							not line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total

			# Include current month's salary if applicable
			if add_month_actual:
				for line in payslip.ps_input_rf_ids:
					if line.rule_id.category_id.code in list_categ:
						accum_month += line.value_final

			# Exclude leave types marked for exclusion
			leave_types = self.env['hr.leave.type'].search([('exclude_calculate_payslip', '=', True)])
			excluded_days = sum(payslip.worked_days_line_ids.filtered(
				lambda w: w.code in leave_types.mapped('name')).mapped('number_of_days'))
			result_days -= excluded_days
			result_days = min(result_days, 30)

			# Scale accumulated monthly salary
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month

		result = accum_salary

		# Calculate for the last three months
		start_of_last_three_months = date1.replace(
			month=max(1, date1.month - 3), day=1)
		last_day_of_prev_month = date1.replace(day=1) - timedelta(days=1)

		payslips = self.env['hr.payslip'].search([
			('date_from', '>=', start_of_last_three_months),
			('date_to', '<=', last_day_of_prev_month),
			('employee_id', '=', self.id),
			('state', 'in', ('done', 'paid'))
		])

		for p in payslips:
			monthly_salary = 0
			for line in p.line_ids:
				if line.salary_rule_id.category_id.code in list_categ and \
						not line.slip_id.contract_id.exclude_from_seniority:
					monthly_salary += line.total
			if result_days > 0:
				monthly_salary = (monthly_salary / 30) * self.get_days_annual(date1)
			result = max(result, monthly_salary)

		return result


	def _compute_worked_days_fallback(self, payslip):
		print("########_compute_worked_days_fallback##########")
		"""Fallback method to compute worked days if 'worked_days_line_ids' lacks data."""
		try:
			worked_days = sum([
				day.number_of_days for day in payslip.contract_id.resource_calendar_id.attendance_ids
				if day.date_from <= payslip.date_to and day.date_to >= payslip.date_from
			])
			print("Fallback Worked Days Calculated:", worked_days)
			return worked_days
		except Exception as e:
			print(f"Error calculating fallback worked days: {e}")
			return 0



	def get_average_paid_annual_less_pay31(self, date, payslip, list_categ):
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True
		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		date1 = fields.Date.from_string(date)
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			last_day_of_prev_month = date1.replace(day=1)
			start_day_of_prev_month = date1.replace(month=1, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (list_categ) \
							and not \
							line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total
				if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
						p_id.date_to.day == 31:
					leave_id = self.env['hr.leave'].search(
						[('request_date_from', '<=', p_id.date_to),
						 ('request_date_to', '>=', p_id.date_to),
						 ('employee_id', '=', self.id),
						 ('state', '=', 'validate')])
					if leave_id and \
							leave_id.holiday_status_id.vacation_pay_31:
						accum_salary = accum_salary - \
									   p_id.contract_id.fix_wage_amount / 30
			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in (list_categ):
							accum_month += line.value_final
					if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
							p_id.date_to.day == 31:
						leave_id = self.env['hr.leave'].search(
							[('request_date_from', '<=', p_id.date_to),
							 ('request_date_to', '>=', p_id.date_to),
							 ('employee_id', '=', self.id),
							 ('state', '=', 'validate')])
						if leave_id and \
								leave_id.holiday_status_id.vacation_pay_31:
							accum_month = accum_month - \
										  p_id.contract_id.fix_wage_amount / 30
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([
				('exclude_calculate_payslip', '=', True)])
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env[
					'hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)])
				days_exclude += sum([work_days.number_of_days for work_days
									 in worked_days_line_ids])
			result_days -= days_exclude
			# if days_exclude != 0 or result_days < 30 and result_days > 0:
			#    if result_days > 30:
			#        result_days = 30
			#    accum_month = (accum_month/30)*result_days
			# if result_days < 0 and accum_month > 0:
			#    accum_month = (accum_month/30)*result_days
			if result_days > 30:
				result_days = 30
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		last_day_of_prev_month = date1.replace(
			day=1) + datetime.timedelta(days=-1)
		auxmonthbegin = 1
		if payslip.date_from.month > 3:
			auxmonthbegin = payslip.date_from.month - 3
		start_day_of_prev_month = date1.replace(month=(auxmonthbegin), day=1)
		payslips = self.env['hr.payslip'].search(
			[('date_from', '>=', start_day_of_prev_month),
			 ('date_to', '<=', last_day_of_prev_month),
			 ('employee_id', '=', self.id),
			 ('state', 'in', ('done', 'paid'))])
		auxmonths = 0
		valmonthbefore = 0
		accum_month = 0
		if self.entry_date.year == payslip.date_to.year and \
				self.entry_date.month > auxmonthbegin:
			return result
		for p_id in payslip_now:
			for line in p_id.ps_input_rf_ids:
				if line.rule_id.category_id.code in (list_categ):
					accum_month += line.value_final
			if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
					p_id.date_to.day == 31:
				leave_id = self.env['hr.leave'].search(
					[('request_date_from', '<=', p_id.date_to),
					 ('request_date_to', '>=', p_id.date_to),
					 ('employee_id', '=', self.id),
					 ('state', '=', 'validate')])
				if leave_id and \
						leave_id.holiday_status_id.vacation_pay_31:
					accum_month = round(accum_month -
										p_id.contract_id.fix_wage_amount / 30)
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		auxmonth = 0
		for p_id in payslips:
			acc_salary = 0
			days_month = 1
			days_month_entry = 1
			if p_id.date_to.year == self.entry_date.year and \
					p_id.date_to.month == self.entry_date.month:
				days_month_entry = sum([work_days.number_of_days for work_days
										in p_id.worked_days_line_ids])
				days_month = 30
			for line in p_id.line_ids:
				if line.salary_rule_id.category_id.code in (list_categ) \
						and not \
						line.slip_id.contract_id.exclude_from_seniority:
					acc_salary += round((line.total /
										 days_month_entry) * (days_month))
			if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
					p_id.date_to.day == 31:
				leave_id = self.env['hr.leave'].search(
					[('request_date_from', '<=', p_id.date_to),
					 ('request_date_to', '>=', p_id.date_to),
					 ('employee_id', '=', self.id),
					 ('state', '=', 'validate')])
				if leave_id and \
						leave_id.holiday_status_id.vacation_pay_31:
					acc_salary = round(acc_salary -
									   p_id.contract_id.fix_wage_amount / 30)
			accum_month = round(accum_month, -1)
			valmonthbefore = round(valmonthbefore, -1)
			acc_salary = round(acc_salary, -1)
			if acc_salary == valmonthbefore:
				auxmonth += 1
			if valmonthbefore == round(accum_month) and \
					acc_salary == valmonthbefore and auxmonth == 2:
				acc_salary = (acc_salary / 30) * \
							 self.get_days_annual(payslip.date_to)
				result = acc_salary
			valmonthbefore = acc_salary
		return result


	def get_average_paid_annual_less_pay31_without_prom(self, date, payslip, list_categ):
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True
		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		date1 = fields.Date.from_string(date)
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			last_day_of_prev_month = date1.replace(day=1)
			start_day_of_prev_month = date1.replace(month=1, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (list_categ) \
							and not \
							line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total
				if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
						p_id.date_to.day == 31:
					leave_id = self.env['hr.leave'].search(
						[('request_date_from', '<=', p_id.date_to),
						 ('request_date_to', '>=', p_id.date_to),
						 ('employee_id', '=', self.id),
						 ('state', '=', 'validate')])
					if leave_id and \
							leave_id.holiday_status_id.vacation_pay_31:
						accum_salary = accum_salary - \
									   p_id.contract_id.fix_wage_amount / 30
			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in (list_categ):
							accum_month += line.value_final
					if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
							p_id.date_to.day == 31:
						leave_id = self.env['hr.leave'].search(
							[('request_date_from', '<=', p_id.date_to),
							 ('request_date_to', '>=', p_id.date_to),
							 ('employee_id', '=', self.id),
							 ('state', '=', 'validate')])
						if leave_id and \
								leave_id.holiday_status_id.vacation_pay_31:
							accum_month = accum_month - \
										  p_id.contract_id.fix_wage_amount / 30
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([
				('exclude_calculate_payslip', '=', True)])
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env[
					'hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)])
				days_exclude += sum([work_days.number_of_days for work_days
									 in worked_days_line_ids])
			result_days -= days_exclude
			# if days_exclude != 0 or result_days < 30 and result_days > 0:
			#    if result_days > 30:
			#        result_days = 30
			#    accum_month = (accum_month/30)*result_days
			# if result_days < 0 and accum_month > 0:
			#    accum_month = (accum_month/30)*result_days
			if result_days > 30:
				result_days = 30
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		return result


	def get_base_average_paid_annual_less_pay31(self, date, payslip, list_categ):
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True
		if self.entry_date >= payslip.date_from:
			return self.get_average_paid_biannual(date, payslip)
		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		date1 = fields.Date.from_string(date)
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			last_day_of_prev_month = date1.replace(day=1)
			start_day_of_prev_month = date1.replace(month=1, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (list_categ) \
							and not \
							line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total
				if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
						p_id.date_to.day == 31:
					leave_id = self.env['hr.leave'].search(
						[('request_date_from', '<=', p_id.date_to),
						 ('request_date_to', '>=', p_id.date_to),
						 ('employee_id', '=', self.id),
						 ('state', '=', 'validate')])
					if leave_id and \
							leave_id.holiday_status_id.vacation_pay_31:
						accum_salary = accum_salary - \
									   p_id.contract_id.fix_wage_amount / 30
			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in (list_categ):
							accum_month += line.value_final
					if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
							p_id.date_to.day == 31:
						leave_id = self.env['hr.leave'].search(
							[('request_date_from', '<=', p_id.date_to),
							 ('request_date_to', '>=', p_id.date_to),
							 ('employee_id', '=', self.id),
							 ('state', '=', 'validate')])
						if leave_id and \
								leave_id.holiday_status_id.vacation_pay_31:
							accum_month = accum_month - \
										  p_id.contract_id.fix_wage_amount / 30
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([
				('exclude_calculate_payslip', '=', True)])
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env[
					'hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)])
				days_exclude += sum([work_days.number_of_days for work_days
									 in worked_days_line_ids])
			result_days -= days_exclude
			# if days_exclude != 0 or result_days < 30 and result_days > 0:
			#    if result_days > 30:
			#        result_days = 30
			#    accum_month = (accum_month/30)*result_days
			# if result_days < 0 and accum_month > 0:
			#    accum_month = (accum_month/30)*result_days
			if result_days > 30:
				result_days = 30
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		last_day_of_prev_month = date1.replace(
			day=1) + datetime.timedelta(days=-1)
		auxmonthbegin = 1
		if payslip.date_from.month > 3:
			auxmonthbegin = payslip.date_from.month - 3
		start_day_of_prev_month = date1.replace(month=(auxmonthbegin), day=1)
		payslips = self.env['hr.payslip'].search(
			[('date_from', '>=', start_day_of_prev_month),
			 ('date_to', '<=', last_day_of_prev_month),
			 ('employee_id', '=', self.id),
			 ('state', 'in', ('done', 'paid'))])
		auxmonths = 0
		valmonthbefore = 0
		accum_month = 0
		if self.entry_date.year == payslip.date_to.year and \
				self.entry_date.month > auxmonthbegin:
			return result
		for p_id in payslip_now:
			for line in p_id.ps_input_rf_ids:
				if line.rule_id.category_id.code in (list_categ):
					accum_month += line.value_final
			if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
					p_id.date_to.day == 31:
				leave_id = self.env['hr.leave'].search(
					[('request_date_from', '<=', p_id.date_to),
					 ('request_date_to', '>=', p_id.date_to),
					 ('employee_id', '=', self.id),
					 ('state', '=', 'validate')])
				if leave_id and \
						leave_id.holiday_status_id.vacation_pay_31:
					accum_month = round(accum_month -
										p_id.contract_id.fix_wage_amount / 30)
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		auxmonth = 0
		for p_id in payslips:
			acc_salary = 0
			days_month = 1
			days_month_entry = 1
			if p_id.date_to.year == self.entry_date.year and \
					p_id.date_to.month == self.entry_date.month:
				days_month_entry = sum([work_days.number_of_days for work_days
										in p_id.worked_days_line_ids])
				days_month = 30
			for line in p_id.line_ids:
				if line.salary_rule_id.category_id.code in (list_categ) \
						and not \
						line.slip_id.contract_id.exclude_from_seniority:
					acc_salary += round((line.total /
										 days_month_entry) * (days_month))
			if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and \
					p_id.date_to.day == 31:
				leave_id = self.env['hr.leave'].search(
					[('request_date_from', '<=', p_id.date_to),
					 ('request_date_to', '>=', p_id.date_to),
					 ('employee_id', '=', self.id),
					 ('state', '=', 'validate')])
				if leave_id and \
						leave_id.holiday_status_id.vacation_pay_31:
					acc_salary = round(acc_salary -
									   p_id.contract_id.fix_wage_amount / 30)
			accum_month = round(accum_month, -1)
			valmonthbefore = round(valmonthbefore, -1)
			acc_salary = round(acc_salary, -1)
			if acc_salary == valmonthbefore:
				auxmonth += 1
			if valmonthbefore == round(accum_month) and \
					acc_salary == valmonthbefore and auxmonth == 2:
				acc_salary = (acc_salary / 30) * \
							 self.get_days_annual(payslip.date_to)
				result = acc_salary
			valmonthbefore = acc_salary
		return result


	def get_average_paid_annual(self, date, payslip):
		print("@@@@@@@@@@@@@@@get_average_paid_annual@@@@@@@@@@@@@@@@")
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True
		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		date1 = fields.Date.from_string(date)
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			last_day_of_prev_month = date1
			start_day_of_prev_month = date1.replace(month=1, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (
							'BASIC', 'AUS', 'AUSINC', 'AUXTRANS') \
							and not \
							line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total
			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in (
								'BASIC', 'AUS', 'AUSINC', 'AUXTRANS'):
							accum_month += line.value_final
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([
				('exclude_calculate_payslip', '=', True)])
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env[
					'hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)])
				days_exclude += sum([work_days.number_of_days for work_days
									 in worked_days_line_ids])
			result_days -= days_exclude
			if result_days > 30:
				result_days = 30
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		return result

	def calculate_prom_aux_otros(self):
		try:
			# Your existing calculation here
			result = some_value / another_value
			return result if result != float('inf') else 0
		except ZeroDivisionError:
			return 0



	

	def get_average_paid_annual_termination(self, date, payslip, list_categ):
		print("&&&&&&&&&&&&&&&&&get_average_paid_annual_termination&&&&&&&&&&&&&&&&&")
		"""Function to obtain the summatory salary with a basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True

		# Check if there is a father contract and if it ended on the given date
		if payslip.contract_id.father_contract_id and payslip.contract_id.father_contract_id.date_end == date:
			add_month_actual = False

		if payslip.state == 'done':
			add_month_actual = False

		# Fetch the current payslip
		payslip_now = self.env['hr.payslip'].search([('id', '=', payslip.id)])
		
		# Check if date is valid before processing
		if date and isinstance(date, str):
			try:
				date1 = fields.Date.from_string(date)
			except ValueError:
				# Handle invalid date string
				return result
		elif isinstance(date, (fields.Date, datetime.date)):
			date1 = date
		else:
			# Handle case where date is None or invalid type
			return result

		result_days = sum(work_days.number_of_days for work_days in payslip_now.worked_days_line_ids)

		if date1:
			# Get all payslips within the year
			last_day_of_prev_month = date1.replace(month=12, day=31)
			start_day_of_prev_month = date1.replace(month=1, day=1)
			payslips = self.env['hr.payslip'].search([
				('date_from', '>=', start_day_of_prev_month),
				('date_to', '<=', last_day_of_prev_month),
				('employee_id', '=', self.id),
				('state', 'in', ('done', 'paid'))
			])

			# Accumulate salary from payslips in the category
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in list_categ and \
							not line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total

				# Exclude vacation pay for the 31st day of the month
				if p_id.date_to and p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
					leave_id = self.env['hr.leave'].search([
						('request_date_from', '<=', p_id.date_to),
						('request_date_to', '>=', p_id.date_to),
						('employee_id', '=', self.id),
						('state', '=', 'validate')
					])
					if leave_id and leave_id.holiday_status_id.vacation_pay_31:
						if p_id.contract_id.fix_wage_amount:
							accum_salary -= p_id.contract_id.fix_wage_amount / 30 if p_id.contract_id.fix_wage_amount else 0

			# If applicable, accumulate the current month's data
			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in list_categ:
							accum_month += line.value_final

					if p_id.date_to and p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
						leave_id = self.env['hr.leave'].search([
							('request_date_from', '<=', p_id.date_to),
							('request_date_to', '>=', p_id.date_to),
							('employee_id', '=', self.id),
							('state', '=', 'validate')
						])
						if leave_id and leave_id.holiday_status_id.vacation_pay_31:
							if p_id.contract_id.fix_wage_amount:
								accum_month -= p_id.contract_id.fix_wage_amount / 30 if p_id.contract_id.fix_wage_amount else 0

			# Exclude days for leave types
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([('exclude_calculate_payslip', '=', True)])
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env['hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)
				])
				days_exclude += sum(work_days.number_of_days for work_days in worked_days_line_ids)

			# Adjust result days and accumulate month salary
			result_days -= days_exclude
			if days_exclude != 0 or (result_days < 30 and result_days > 0):
				if result_days > 30:
					result_days = 30
				accum_month = (accum_month / 30) * result_days if accum_month and result_days else 0

			# Check if result_days is not negative
			if result_days < 0 and accum_month > 0:
				accum_month = (accum_month / 30) * result_days if result_days else 0

			accum_salary += accum_month

		# Set the result as accumulated salary
		result = accum_salary

		# Ensure entry_date is not None or False before accessing year or month
		if self.entry_date and isinstance(self.entry_date, (fields.Date, fields.Datetime)):
			for p_id in payslip_now:
				if p_id.date_to and isinstance(p_id.date_to, (fields.Date, fields.Datetime)):
					if p_id.date_to.year == self.entry_date.year and p_id.date_to.month == self.entry_date.month:
						return result

		# Calculate the average salary for the last three months
		if date1:
			last_day_of_prev_month = date1.replace(day=1) + datetime.timedelta(days=-1)
			if payslip.date_from and isinstance(payslip.date_from, (fields.Date, datetime.date)):
				auxmonthbegin = 1 if payslip.date_from.month <= 3 else payslip.date_from.month - 3
				start_day_of_prev_month = date1.replace(month=auxmonthbegin, day=1)

				payslips = self.env['hr.payslip'].search([
					('date_from', '>=', start_day_of_prev_month),
					('date_to', '<=', last_day_of_prev_month),
					('employee_id', '=', self.id),
					('state', 'in', ('done', 'paid'))
				])

				auxmonths = 0
				valmonthbefore = 0
				accum_month = 0

				# Calculate accumulated months' salary
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in list_categ:
							accum_month += line.value_final

					if p_id.date_to and p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
						leave_id = self.env['hr.leave'].search([
							('request_date_from', '<=', p_id.date_to),
							('request_date_to', '>=', p_id.date_to),
							('employee_id', '=', self.id),
							('state', '=', 'validate')
						])
						if leave_id and leave_id.holiday_status_id.vacation_pay_31:
							if p_id.contract_id.fix_wage_amount:
								accum_month -= p_id.contract_id.fix_wage_amount / 30 if p_id.contract_id.fix_wage_amount else 0

				result_days = sum(work_days.number_of_days for work_days in payslip_now.worked_days_line_ids)

				auxmonth = 0
				for p_id in payslips:
					acc_salary = 0
					days_month = 1
					days_month_entry = 1

					# Ensure that both self.entry_date and p_id.date_to are valid date objects
					if self.entry_date and isinstance(self.entry_date, (fields.Date, fields.Datetime)):
						if p_id.date_to and isinstance(p_id.date_to, (fields.Date, fields.Datetime)):
							if p_id.date_to.year == self.entry_date.year and p_id.date_to.month == self.entry_date.month:
								days_month_entry = sum(work_days.number_of_days for work_days in p_id.worked_days_line_ids) or 1  # Avoid division by 0
								days_month = 30

								for line in p_id.line_ids:
									if line.salary_rule_id.category_id.code in list_categ and \
											not line.slip_id.contract_id.exclude_from_seniority:
										# Avoid division by zero for days_month_entry
										acc_salary = round((line.total / days_month_entry) * days_month) if days_month_entry else 0

						if p_id.date_to and p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
							leave_id = self.env['hr.leave'].search([
								('request_date_from', '<=', p_id.date_to),
								('request_date_to', '>=', p_id.date_to),
								('employee_id', '=', self.id),
								('state', '=', 'validate')
							])
							if leave_id and leave_id.holiday_status_id.vacation_pay_31:
								if p_id.contract_id.fix_wage_amount:
									acc_salary -= p_id.contract_id.fix_wage_amount / 30 if p_id.contract_id.fix_wage_amount else 0

						# Final calculations based on accumulated months
						if acc_salary == valmonthbefore:
							auxmonth += 1
						if valmonthbefore == round(accum_month) and acc_salary == valmonthbefore and auxmonths <= 2:
							accum_month = 0
						else:
							valmonthbefore = acc_salary

		# Compute the average based on the last three months
		if auxmonth == 2:
			result = round(result / 3) if result else 0

		return result


	def get_average_paid_annual_termination_seq(self, date, payslip, seqs):
		print("@@@@@@@@@@@@@@@@@@@@get_average_paid_annual_termination_seq@@@@@@@@@@@@@@@@@@@@")
		"""Function to obtain the summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True

		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False

		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id),
			 ('state', '=', 'draft')])
		
		date1 = fields.Date.from_string(date)
		result_days = sum([work_days.number_of_days for work_days in payslip_now.worked_days_line_ids])
		
		# Ensure date1 is valid
		if date1:
			last_day_of_prev_month = date1.replace(month=12, day=31)
			start_day_of_prev_month = date1.replace(month=1, day=1)

			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])

			for p_id in payslips:
				for line in p_id.line_ids:
					if str(line.salary_rule_id.sequence) in (seqs) and not line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total
				
				# Handle 31-day months for special leave cases
				if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
					leave_id = self.env['hr.leave'].search(
						[('request_date_from', '<=', p_id.date_to),
						 ('request_date_to', '>=', p_id.date_to),
						 ('employee_id', '=', self.id),
						 ('state', '=', 'validate')])
					
					if leave_id and leave_id.holiday_status_id.vacation_pay_31:
						accum_salary -= p_id.contract_id.fix_wage_amount / 30

			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if str(line.rule_id.sequence) in (seqs):
							accum_month += line.value_final
					
					if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
						leave_id = self.env['hr.leave'].search(
							[('request_date_from', '<=', p_id.date_to),
							 ('request_date_to', '>=', p_id.date_to),
							 ('employee_id', '=', self.id),
							 ('state', '=', 'validate')])
						
						if leave_id and leave_id.holiday_status_id.vacation_pay_31:
							accum_month -= p_id.contract_id.fix_wage_amount / 30

			# Handle days exclusion
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([
				('exclude_calculate_payslip', '=', True)])
			
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env['hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)])
				
				days_exclude += sum([work_days.number_of_days for work_days in worked_days_line_ids])
			
			result_days -= days_exclude
			if days_exclude != 0 or (0 < result_days < 30):
				result_days = min(result_days, 30)
				accum_month = (accum_month / 30) * result_days
			
			accum_salary += accum_month

		result = accum_salary
		
		# Fix: Ensure self.entry_date exists before accessing its year
		if self.entry_date:
			last_day_of_prev_month = date1.replace(day=1) + datetime.timedelta(days=-1)
			auxmonthbegin = max(1, payslip.date_from.month - 3)
			start_day_of_prev_month = date1.replace(month=auxmonthbegin, day=1)

			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])

			auxmonths = 0
			valmonthbefore = 0
			accum_month = 0

			# Check if entry_date matches the payslip year and month
			if self.entry_date.year == payslip.date_to.year and self.entry_date.month > auxmonthbegin:
				return result

			for p_id in payslip_now:
				for line in p_id.ps_input_rf_ids:
					if str(line.rule_id.sequence) in (seqs):
						accum_month += line.value_final
				
				if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
					leave_id = self.env['hr.leave'].search(
						[('request_date_from', '<=', p_id.date_to),
						 ('request_date_to', '>=', p_id.date_to),
						 ('employee_id', '=', self.id),
						 ('state', '=', 'validate')])
					
					if leave_id and leave_id.holiday_status_id.vacation_pay_31:
						accum_month -= round(p_id.contract_id.fix_wage_amount / 30)
				
				result_days = sum([work_days.number_of_days for work_days in payslip_now.worked_days_line_ids])

				auxmonth = 0
				for p_id in payslips:
					acc_salary = 0
					days_month = 30
					days_month_entry = sum([work_days.number_of_days for work_days in p_id.worked_days_line_ids]) or 30
					
					for line in p_id.line_ids:
						if str(line.salary_rule_id.sequence) in (seqs) and not line.slip_id.contract_id.exclude_from_seniority:
							acc_salary += round((line.total / days_month_entry) * days_month)

					if p_id.date_to.month in [1, 3, 5, 7, 8, 10, 12] and p_id.date_to.day == 31:
						leave_id = self.env['hr.leave'].search(
							[('request_date_from', '<=', p_id.date_to),
							 ('request_date_to', '>=', p_id.date_to),
							 ('employee_id', '=', self.id),
							 ('state', '=', 'validate')])
						
						if leave_id and leave_id.holiday_status_id.vacation_pay_31:
							acc_salary -= round(p_id.contract_id.fix_wage_amount / 30)

					if acc_salary == valmonthbefore:
						auxmonth += 1
					
					if valmonthbefore == round(accum_month) and acc_salary == valmonthbefore and auxmonth == 2:
						acc_salary = (acc_salary / 30) * self.get_days_annual(payslip.contract_id.date_end)
						result = acc_salary
					
					valmonthbefore = acc_salary

		return result



	def get_average_paid_biannual_termination(self, date, payslip, list_categ):
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True
		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False
		if payslip.state == 'done':
			add_month_actual = False
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		if date.month == 12 and payslip.date_from.month == 1:
			date1 = fields.Date.from_string(payslip.date_from)
		else:
			date1 = fields.Date.from_string(date)
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			if date1.month <= 6:
				last_day_of_prev_month = date1.replace(month=6, day=30)
				start_day_of_prev_month = date1.replace(month=1, day=1)
			else:
				last_day_of_prev_month = date1.replace(month=12, day=31)
				start_day_of_prev_month = date1.replace(month=7, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (list_categ) \
							and not \
							line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total
			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in (list_categ):
							accum_month += line.value_final
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([
				('exclude_calculate_payslip', '=', True)])
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env[
					'hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)])
				days_exclude += sum([work_days.number_of_days for work_days
									 in worked_days_line_ids])
			result_days -= days_exclude
			if days_exclude != 0 or result_days < 30 and result_days > 0:
				if result_days > 30:
					result_days = 30
				accum_month = (accum_month / 30) * result_days
			if result_days < 0 and accum_month > 0:
				accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		# Calculate before three months is the same salary Basic
		last_day_of_prev_month = date1.replace(
			day=1) + datetime.timedelta(days=-1)
		auxmonthbegin = 1
		if payslip.date_from.month > 3:
			auxmonthbegin = payslip.date_from.month - 3
		start_day_of_prev_month = date1.replace(month=(auxmonthbegin), day=1)
		payslips = self.env['hr.payslip'].search(
			[('date_from', '>=', start_day_of_prev_month),
			 ('date_to', '<=', last_day_of_prev_month),
			 ('employee_id', '=', self.id),
			 ('state', 'in', ('done', 'paid'))])
		auxmonths = 0
		valmonthbefore = 0
		accum_month = 0
		for p_id in payslip_now:
			for line in p_id.ps_input_rf_ids:
				if line.rule_id.category_id.code in (list_categ):
					accum_month += line.value_final
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		for p_id in payslips:
			acc_salary = 0
			for line in p_id.line_ids:
				if line.salary_rule_id.category_id.code in (list_categ) \
						and not \
						line.slip_id.contract_id.exclude_from_seniority:
					acc_salary += line.total
			if valmonthbefore == round(accum_month) and \
					acc_salary == valmonthbefore and \
					result_days == 30:
				acc_salary = (acc_salary / 30) * \
							 self.get_days_biannual(payslip.contract_id.date_end)
				result = acc_salary
			valmonthbefore = acc_salary
		return result


	def get_average_paid_biannual(self, date, payslip, list_categ=(
			'BASIC', 'AUS', 'AUSINC', 'AUXTRANS', 'AJUSSAL', 'AUSAJUS')):
		print("**************get_average_paid_biannual****************")
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		add_month_actual = True
		if payslip.contract_id.father_contract_id:
			if payslip.contract_id.father_contract_id.date_end == date:
				add_month_actual = False
		date1 = fields.Date.from_string(date)
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			if date1.month <= 6:
				last_day_of_prev_month = date1
				start_day_of_prev_month = date1.replace(month=1, day=1)
			else:
				last_day_of_prev_month = date1
				start_day_of_prev_month = date1.replace(month=7, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (list_categ) \
							and not \
							line.slip_id.contract_id.exclude_from_seniority:
						accum_salary += line.total
			if add_month_actual:
				for p_id in payslip_now:
					for line in p_id.ps_input_rf_ids:
						if line.rule_id.category_id.code in (list_categ):
							accum_month += line.value_final
			days_exclude = 0
			leaves_type_ids = self.env['hr.leave.type'].search([
				('exclude_calculate_payslip', '=', True)])
			for leave_type in leaves_type_ids:
				worked_days_line_ids = self.env[
					'hr.payslip.worked_days'].search([
					('payslip_id', '=', payslip.id),
					('code', '=', leave_type.name)])
				days_exclude += sum([work_days.number_of_days for work_days
									 in worked_days_line_ids])
			result_days -= days_exclude
			if result_days > 30:
				result_days = 30
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		return result


	def get_average_paid_quarterly(self, date, payslip, list_categ):
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		date1 = fields.Date.from_string(date)
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			if date1.month <= 3:
				last_day_of_prev_month = date1
				start_day_of_prev_month = date1.replace(month=1, day=1)
			else:
				last_day_of_prev_month = date1.replace(
					day=calendar.monthrange(date1.year, date1.month)[1])
				start_day_of_prev_month = date1.replace(
					month=date1.month - 2, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (list_categ):
						accum_salary += line.total
			for p_id in payslip_now:
				for line in p_id.ps_input_rf_ids:
					if line.rule_id.category_id.code in (list_categ):
						accum_month += line.value_final
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		return result


	def get_average_paid_quarterly_biannual(self, date, payslip, list_categ):
		"""Function obtain summatory salary with basic category."""
		result = 0
		accum_salary = 0
		accum_month = 0
		date1 = fields.Date.from_string(date)
		payslip_now = self.env['hr.payslip'].search(
			[('id', '=', payslip.id)])
		result_days = sum([work_days.number_of_days for work_days
						   in payslip_now.worked_days_line_ids])
		if date1:
			if date1.month <= 3:
				last_day_of_prev_month = date1
				start_day_of_prev_month = date1.replace(month=1, day=1)
			elif date1.month in (7, 8):
				last_day_of_prev_month = date1
				start_day_of_prev_month = date1.replace(month=7, day=1)
			else:
				last_day_of_prev_month = date1.replace(
					day=calendar.monthrange(date1.year, date1.month)[1])
				start_day_of_prev_month = date1.replace(
					month=date1.month - 2, day=1)
			payslips = self.env['hr.payslip'].search(
				[('date_from', '>=', start_day_of_prev_month),
				 ('date_to', '<=', last_day_of_prev_month),
				 ('employee_id', '=', self.id),
				 ('state', 'in', ('done', 'paid'))])
			for p_id in payslips:
				for line in p_id.line_ids:
					if line.salary_rule_id.category_id.code in (list_categ):
						accum_salary += line.total
			for p_id in payslip_now:
				for line in p_id.ps_input_rf_ids:
					if line.rule_id.category_id.code in (list_categ):
						accum_month += line.value_final
			accum_month = (accum_month / 30) * result_days
			accum_salary += accum_month
		result = accum_salary
		return result


	def day_week_friday(self, date):
		if date and date.strftime("%w") == '5':
			return True
		return False


	def get_salary_leave(self, payslip, event, field='wage'):
		# Obtain contract for calculate values in leaves
		res = 0
		if payslip and event:
			type_leave_id = self.env['hr.leave.type'].search(
				[('name', '=', event)])
			if type_leave_id:
				leave_id = self.env['hr.leave'].search(
					[('request_date_to', '>=', payslip.date_from),
					 ('request_date_from', '<', payslip.date_from),
					 ('employee_id', '=', payslip.employee_id),
					 ('holiday_status_id', '=', type_leave_id.id),
					 ('state', '=', 'validate')])
				if not leave_id:
					leave_id = self.env['hr.leave'].search(
						[('request_date_from', '<', payslip.date_to),
						 ('request_date_from', '>', payslip.date_from),
						 ('employee_id', '=', payslip.employee_id),
						 ('holiday_status_id', '=', type_leave_id.id),
						 ('state', '=', 'validate')])
				if leave_id:
					contract_id = self.env['hr.contract'].search(
						[('date_start', '<=', leave_id.request_date_from),
						 ('date_end', '>=', leave_id.request_date_from),
						 ('employee_id', '=', payslip.employee_id),
						 ('state', '=', 'close')])
					if not contract_id:
						contract_id = self.env['hr.contract'].search(
							[('date_start', '<=', leave_id.request_date_from),
							 ('employee_id', '=', payslip.employee_id),
							 ('state', '=', 'open')])
					if contract_id:
						if field == 'fix_wage_amount':
							res = contract_id.fix_wage_amount
						elif field == 'flex_wage_amount':
							res = contract_id.flex_wage_amount
						else:
							res = contract_id.wage
		return res
