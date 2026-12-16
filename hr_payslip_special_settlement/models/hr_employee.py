from dateutil.relativedelta import relativedelta
import datetime
from odoo import models, api, fields, _
import logging


_logger = logging.getLogger(__name__)

class HrEmployee(models.Model):
	_inherit = "hr.employee"


	def get_days_exclude_payslip(self, date):
		days_exclude = 0
		leaves_type_ids = self.env['hr.leave.type'].search([
			('exclude_calculate_payslip', '=', True)])
		payslip_ids = self.env['hr.payslip'].search([
			('employee_id', '=', self.id),
			('date_from', '>=', date)]).ids
		for leave_type in leaves_type_ids:
			worked_days_line_ids = self.env['hr.payslip.worked_days'].search([
				('employee_id', '=', self.id),
				('code', '=', leave_type.name),
				('payslip_id', 'in', payslip_ids)])
			days_exclude += sum([work_days.number_of_days for work_days
								 in worked_days_line_ids
								 if not
								 work_days.contract_id.exclude_from_seniority])
		return days_exclude


	def get_days_biannual(self, date_to_payroll):
		month = int(date_to_payroll.month)
		bck_month = month
		if month <= 6:
			month = 1
		else:
			month = 7
		type_id = self.env['type.settlement'].search(
			[('pay_type', '=', 'biannual'),
			 ('start_month', '=', month)])

		if not type_id:
			# raise ValueError("No settlement type found for the given payslip date.")
			return 0
		month = bck_month

		contract = self.env['hr.contract']
		contract_id = contract.search([
			('employee_id', '=', self.id),
			('exclude_from_seniority', '=', False)],
			order='date_start asc', limit=1)
		
		if contract_id.date_start.year < date_to_payroll.year:
			contract_date_simulate = datetime.date(date_to_payroll.year, 1, 1)
		else:
			contract_date_simulate = contract_id.date_start


		total_days = 0
		if date_to_payroll and type_id:
			assign_month_ids = type_id.assign_month_ids.filtered(
				lambda t: month >= int(t.start_month) >= contract_date_simulate.month)
			
			for assign_id in assign_month_ids:
				if contract_date_simulate.month == int(assign_id.start_month):
					if contract_date_simulate.day == 1:
						total_days += assign_id.days_assign
					else:
						if assign_id.end_day > 30 or int(assign_id.end_month) == 2:
							if contract_date_simulate.day > 1 and date_to_payroll.day < assign_id.end_day:
								total_days = date_to_payroll.day - contract_date_simulate.day + 1
							else:
								total_days = 30 - contract_date_simulate.day + 1
						else:
							total_days = assign_id.end_day - contract_date_simulate.day + 1
				elif date_to_payroll.month == int(assign_id.end_month):
					if date_to_payroll.day == assign_id.end_day:
						total_days += assign_id.days_assign
					else:
						total_days += date_to_payroll.day
				else:
					total_days += assign_id.days_assign

		# Check start_month and start_day before creating date_payslip
		start_month = int(type_id.start_month)
		start_day = type_id.start_day
		if 1 <= start_month <= 12 and 1 <= start_day <= 31:
			date_payslip = datetime.date(date_to_payroll.year, start_month, start_day)
		else:
			raise ValueError("Invalid start month or start day for payslip date")

		#_logger.info("Calculate total days %s", total_days)
		total_days -= self.get_days_exclude_payslip(date_payslip)
		
		return total_days

	def get_base_days_biannual(self, date_to_payroll):
		month = date_to_payroll.month
		if month <= 6:
			monnt = 1
		else:
			month = 7
		type_id = self.env['type.settlement'].search(
			[('pay_type', '=', 'biannual'),
			 ('start_month', '=', month)])
		contract = self.env['hr.contract']
		contract_id = contract.search([
			('employee_id', '=', self.id),
			('exclude_from_seniority', '=', False)],
			order='date_start asc', limit=1)
		if contract_id.date_start.year < date_to_payroll.year:
			contract_date_simulate = datetime.date(date_to_payroll.year, 1, 1)
		else:
			contract_date_simulate = contract_id.date_start
		if date_to_payroll.day == 31:
			date_to_payroll = date_to_payroll.replace(day=30)
		total_days = 0
		if date_to_payroll and type_id:
			assign_month_ids = \
				type_id.assign_month_ids.filtered(
					lambda t:
					month >= t.start_month >= contract_date_simulate.month)
			for assign_id in assign_month_ids:
				if contract_date_simulate.month == int(assign_id.start_month):
					if contract_date_simulate.day == 1:
						total_days += assign_id.days_assign
					else:
						if assign_id.end_day > 30 or int(assign_id.end_month) == 2:
							total_days = 30 - contract_date_simulate.day + 1
						else:
							total_days = assign_id.end_day - contract_date_simulate.day + 1
				elif date_to_payroll.month == int(assign_id.end_month):
					if date_to_payroll.day == assign_id.end_day:
						total_days += assign_id.days_assign
					else:
						total_days += date_to_payroll.day
				else:
					total_days += assign_id.days_assign
		date_payslip = datetime.date(date_to_payroll.year,
									 type_id.start_month, type_id.start_day)
		total_days = total_days - self.get_days_exclude_payslip(date_payslip)
		return total_days


	def get_days_annual(self, date_to_payroll):
		# Check if date_to_payroll is a valid date
		if not date_to_payroll or not isinstance(date_to_payroll, (datetime.date, fields.Date)):
			# Log error or raise exception
			return 0  # or handle this case as appropriate for your system

		month = date_to_payroll.month
		type_id = self.env['type.settlement'].search([('pay_type', '=', 'annual')])
		contract = self.env['hr.contract']
		contract_id = contract.search([
			('employee_id', '=', self.id),
			('exclude_from_seniority', '=', False)],
			order='date_start asc', limit=1)
		
		if not contract_id or not contract_id.date_start:
			# Log error or raise exception
			return 0  # or handle this case as appropriate

		# Simulate contract start date for the calculation
		if contract_id.date_start.year < date_to_payroll.year:
			contract_date_simulate = datetime.date(date_to_payroll.year, 1, 1)
		else:
			contract_date_simulate = contract_id.date_start
		
		total_days = 0
		if type_id:
			assign_month_ids = type_id.assign_month_ids.filtered(
				lambda t: month >= int(t.start_month) >= contract_date_simulate.month
			)
			for assign_id in assign_month_ids:
				if contract_date_simulate.month == int(assign_id.start_month) and \
						date_to_payroll.month != int(assign_id.end_month):
					if contract_date_simulate.day == 1:
						total_days += assign_id.days_assign
					else:
						end_day = min(assign_id.end_day, 30)
						total_days = end_day - contract_date_simulate.day + 1
				elif date_to_payroll.month == int(assign_id.end_month):
					if date_to_payroll.day == assign_id.end_day:
						if contract_date_simulate.day > int(assign_id.start_day) and \
							contract_date_simulate.month == int(assign_id.start_month):
							total_days = assign_id.days_assign - contract_date_simulate.day + 1
						else:
							total_days += assign_id.days_assign
					elif contract_id.date_start.month == date_to_payroll.month and \
							contract_id.date_end and contract_id.date_end.month == date_to_payroll.month:
						total_days = date_to_payroll.day - contract_date_simulate.day + 1
					elif contract_id.date_start.month == date_to_payroll.month and \
							not contract_id.date_end:
						total_days = date_to_payroll.day - contract_date_simulate.day + 1
					else:
						total_days += min(date_to_payroll.day, 30)
				else:
					total_days += assign_id.days_assign
		
		# Validate start_month and start_day
		start_month = max(1, min(int(type_id.start_month), 12)) if type_id else 1
		start_day = max(1, min(type_id.start_day, 31)) if type_id else 1
		
		# Create date_payslip with validated month and day
		try:
			date_payslip = datetime.date(date_to_payroll.year, start_month, start_day)
		except ValueError:
			# Handle invalid date (e.g., February 31)
			date_payslip = datetime.date(date_to_payroll.year, start_month, 1)
		
		total_days = total_days - self.get_days_exclude_payslip(date_payslip)
		return max(total_days, 0)  # Ensure we don't return negative days

	# def get_days_annual(self, date'/''_to_payroll):
	#     month = date_to_payroll.month
	#     type_id = self.env['type.settlement'].search([('pay_type', '=', 'annual')], limit=1)
		
	#     if not type_id:
	#         # Instead of raising an error, return 0 or some default value
	#         return 0  # Or you can return an error message like "No valid settlement type"
		
	#     contract = self.env['hr.contract']
	#     contract_id = contract.search([
	#         ('employee_id', '=', self.id),
	#         ('exclude_from_seniority', '=', False)],
	#         order='date_start asc', limit=1)
		
	#     if contract_id.date_start.year < date_to_payroll.year:
	#         contract_date_simulate = datetime.date(date_to_payroll.year, 1, 1)
	#     else:
	#         contract_date_simulate = contract_id.date_start
		
	#     total_days = 0
	#     if date_to_payroll and type_id:
	#         assign_month_ids = type_id.assign_month_ids.filtered(
	#             lambda t: month >= t.start_month >= contract_date_simulate.month)
	#         for assign_id in assign_month_ids:
	#             if contract_date_simulate.month == assign_id.start_month and date_to_payroll.month != assign_id.end_month:
	#                 if contract_date_simulate.day == 1:
	#                     total_days += assign_id.days_assign
	#                 else:
	#                     if assign_id.end_day > 30 or assign_id.end_month == 2:
	#                         assign_id.end_day = 30
	#                     total_days = assign_id.end_day - contract_date_simulate.day + 1
	#             elif date_to_payroll.month == assign_id.end_month:
	#                 if date_to_payroll.day == assign_id.end_day:
	#                     total_days += assign_id.days_assign
	#                 else:
	#                     total_days += min(date_to_payroll.day, 30)
	#             else:
	#                 total_days += assign_id.days_assign
		
	#     date_payslip = datetime.date(date_to_payroll.year, type_id.start_month, type_id.start_day)
	#     total_days -= self.get_days_exclude_payslip(date_payslip)
		
	#     return total_days


	def get_base_days_annual(self, date_to_payroll):
		month = date_to_payroll.month
		type_id = self.env['type.settlement'].search(
			[('pay_type', '=', 'annual')])
		contract = self.env['hr.contract']
		contract_id = contract.search([
			('employee_id', '=', self.id),
			('exclude_from_seniority', '=', False)],
			order='date_start asc', limit=1)
		if contract_id.date_start.year < date_to_payroll.year:
			contract_date_simulate = datetime.date(date_to_payroll.year, 1, 1)
		else:
			contract_date_simulate = contract_id.date_start
		total_days = 0
		if date_to_payroll and type_id:
			assign_month_ids = \
				type_id.assign_month_ids.filtered(
					lambda t:
					month >= t.start_month >= contract_date_simulate.month)
			for assign_id in assign_month_ids:
				if contract_date_simulate.month == int(assign_id.start_month) and \
						date_to_payroll.month != int(assign_id.end_month):
					if contract_date_simulate.day == 1:
						total_days += assign_id.days_assign
					else:
						if assign_id.end_day > 30 or int(assign_id.end_month) == 2:
							total_days = 30 - contract_date_simulate.day + 1
						else:
							total_days = assign_id.end_day - contract_date_simulate.day + 1
				elif contract_date_simulate.month == int(assign_id.start_month) and \
						date_to_payroll.month == int(assign_id.end_month):
					if contract_date_simulate.day == 1:
						total_days += assign_id.days_assign
					else:
						if assign_id.end_day > 30 or int(assign_id.end_month) == 2:
							total_days = 30 - contract_date_simulate.day + 1
						else:
							total_days = assign_id.end_day - contract_date_simulate.day + 1
				elif date_to_payroll.month == int(assign_id.end_month):
					if date_to_payroll.day == assign_id.end_day:
						total_days += assign_id.days_assign
					else:
						if date_to_payroll.day >= 30:
							total_days += 30
						else:
							total_days += date_to_payroll.day
				else:
					total_days += assign_id.days_assign
		date_payslip = datetime.date(date_to_payroll.year,
									 type_id.start_month, type_id.start_day)
		total_days = total_days - self.get_days_exclude_payslip(date_payslip)
		return total_days


	def calculate_year_input(self, payslip):
		restriction = 0
		entry_date = str(self.entry_date) + ' ' + '00:00:00'
		start = datetime.datetime.strptime(entry_date, '%Y-%m-%d %H:%M:%S')
		if start.year < 1991:
			restriction = 1
		return restriction


	def calculate_days_compensation(self, payslip):
		days_result = 0
		if payslip:
			employee = self
			if employee.entry_date:
				if payslip.contract_completion_id:
					today = str(payslip.contract_completion_id.date) + \
						' ' + '00:00:00'
				else:
					today = str(payslip.date_to) + ' ' + '00:00:00'
				entry_date = str(employee.entry_date) + ' ' + '00:00:00'
				start = datetime.datetime.strptime(
					entry_date, '%Y-%m-%d %H:%M:%S')
				ends = datetime.datetime.strptime(today, '%Y-%m-%d %H:%M:%S')
				diff = relativedelta(ends, start)
				if ends.day > start.day:
					diff.days += 1
				if diff.days == 31:
					diff.days = 30
				if ends.month == 2:
					if ends.year % 4 == 0:
						if ends.day == 29:
							diff.days += 1
					else:
						if ends.day == 28:
							diff.days += 2
				days_result = diff.days + diff.months * 30 + diff.years * 360
		return days_result


	def calculate_year_input(self, payslip):
		restriction = 0
		entry_date = str(self.entry_date) + ' ' + '00:00:00'
		start = datetime.datetime.strptime(entry_date, '%Y-%m-%d %H:%M:%S')
		if start.year < 1991:
			restriction = 1
		return restriction


	def get_days_leave(self, leave, payslip):
		total = 0
		allocation_ids = self.env['hr.leave.allocation'].search(
			[('holiday_status_id', '=', leave),
			 ('employee_id', '=', self.id),
			 ('state', '=', 'validate')])
		total_allocation = sum([allocation.number_of_days_display for allocation
								in allocation_ids])
		leave_ids = self.env['hr.leave'].search(
			[('holiday_status_id', '=', leave),
			 ('employee_id', '=', self.id),
			 ('state', '=', 'validate')])
		total_leaves = sum([leave.number_of_days_display for leave
							in leave_ids])
		total = total_allocation - total_leaves
		start_date = str(payslip.date_from) + ' ' + '00:00:00'
		end_date = str(payslip.date_to) + ' ' + '00:00:00'
		start = datetime.datetime.strptime(start_date, '%Y-%m-%d %H:%M:%S')
		ends = datetime.datetime.strptime(end_date, '%Y-%m-%d %H:%M:%S')
		diff = relativedelta(ends, start)
		days_month = int(diff.days) + 1
		if days_month > 30 or ends.day >= 28:
			days_month = 30
		if ends.month == 2:
			if ends.day >= 28:
				days_month = 30
		days_accu = (1.25 / 30) * days_month
		total = total + days_accu
		return total


	def imprimir_valores(self, value, name):
		print("MAPFFF11Value", value)
		print("MAPFFF11name", name)
		return True


	def holidays_month_actual(self, date, payslip):
		allocation_ids = self.env['hr.leave.allocation'].search([
			('holiday_status_id.autocalculate_leave', '=', True),
			('employee_id', '=', self.id),
			('state', '=', 'validate')])
		total_allocation = sum(
			[allocation.number_of_days_display for
			 allocation in allocation_ids])
		leave_ids = self.env['hr.leave'].search([
			('holiday_status_id.autocalculate_leave', '=', True),
			('employee_id', '=', self.id),
			('state', '=', 'validate'),
			('request_date_to', '<=', date)])
		total_leaves = sum([leave.number_of_days_display for leave
							in leave_ids])
		total = total_allocation - total_leaves
		start_date = str(payslip.date_from) + ' ' + '00:00:00'
		end_date = str(payslip.date_to) + ' ' + '23:59:59'
		days_month = 0
		if payslip.date_from != payslip.date_to:
			start = datetime.datetime.strptime(start_date, '%Y-%m-%d %H:%M:%S')
			ends = datetime.datetime.strptime(end_date, '%Y-%m-%d %H:%M:%S')
			diff = relativedelta(ends, start)
			days_month = int(diff.days) + 1

			if days_month > 30 or ends.day >= 28:
				days_month = 30
			if ends.month == 2:
				if ends.day >= 28:
					days_month = 30
		result_days = sum([work_days.number_of_days for work_days
						   in payslip.worked_days_line_ids])
		if result_days < 0:
			days_month += result_days - 1
		days_accu = round((1.25 / 30) * days_month, 2)
		total = total + days_accu
		return total


	def calculate_days_compensation_tf(self, payslip):
		days_result = 0
		if payslip:
			employee = self
			if payslip.contract_id.date_end:
				date_from = str(payslip.date_to) + ' ' + '00:00:00'
				date_to = str(payslip.contract_id.date_end) + ' ' + '00:00:00'
				start = datetime.datetime.strptime(
					date_from, '%Y-%m-%d %H:%M:%S')
				ends = datetime.datetime.strptime(date_to, '%Y-%m-%d %H:%M:%S')
				diff = relativedelta(ends, start)
				diff.days
				if diff.days == 31:
					diff.days = 30
				days_result = diff.days + diff.months * 30 + diff.years * 360
		return days_result


	def get_holidays_retroactive(self, date_payroll, event):
		"""Get holidays between dates novelty."""
		event_id = self.env['hr.novelty.event'].search([('name', '=', event)])
		tz_name = self._context.get('tz') or self.env.user.tz or 'UTC'
		total_days = 0
		if event_id:
			novelty_ids = self.env['hr.novelty'].search(
				[('employee_id', '=', self.id),
				 ('event_id', '=', event_id.id),
				 ('state', '=', 'approved')])
			for novelty in novelty_ids:
				leave_ids = self.env['hr.leave'].search([
					('holiday_status_id.autocalculate_leave', '=', True),
					('employee_id', '=', self.id),
					('state', '=', 'validate'),
					('request_date_to', '>=', novelty.start_date),
					('request_date_from', '<=', date_payroll)])
				for leave in leave_ids:
					l_start = str(leave.request_date_from) + ' ' + '00:00:00'
					l_end = str(leave.request_date_to) + ' ' + '00:00:00'
					l_start = datetime.datetime.strptime(
						l_start, '%Y-%m-%d %H:%M:%S')
					l_end = datetime.datetime.strptime(
						l_end, '%Y-%m-%d %H:%M:%S')
					if novelty.start_date <= l_start:
						start = l_start
					else:
						start = novelty.start_date
					if novelty.end_date <= l_end:
						ends = novelty.end_date
					else:
						ends = l_end
					diff = relativedelta(ends, start)
					days = int(diff.days)
					if ends.month == 2:
						if ends.day >= 28:
							days += 2
					total_days = days
		return total_days


	def get_workdays_retroactive(self, date_payroll, event):
		"""Get novelty of current month and previous month approved."""
		event_id = self.env['hr.novelty.event'].search([('name', '=', event)])
		tz_name = self._context.get('tz') or self.env.user.tz or 'UTC'
		total_days = 0
		if event_id:
			novelty_ids = self.env['hr.novelty'].search(
				[('employee_id', '=', self.id),
				 ('event_id', '=', event_id.id),
				 ('state', '=', 'approved')])
			for novelty in novelty_ids:
				start = novelty.start_date
				ends = novelty.end_date
				diff = relativedelta(ends, start)
				days = int(diff.days) + int(diff.months) * 30
				if diff.days > 30:
					days -= 1
				if ends.month == 2:
					if ends.day >= 28:
						days += 2
				total_days = days - \
					self.get_holidays_retroactive(date_payroll, event)
		return total_days