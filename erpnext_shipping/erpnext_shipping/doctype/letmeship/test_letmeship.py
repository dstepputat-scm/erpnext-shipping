# Copyright (c) 2020, Frappe and Contributors
# See license.txt

import unittest

import frappe

from erpnext_shipping.erpnext_shipping.doctype.letmeship.letmeship import (
	LetMeShipUtils,
	decode_document_data,
	get_academic_title,
	get_address_lines,
	get_error_message,
	parse_amount,
)


class TestLetMeShip(unittest.TestCase):
	def setUp(self):
		self.utils = LetMeShipUtils(base_url="", api_id="", api_password="")

	def test_parse_amount(self):
		self.assertEqual(parse_amount("520.00"), 520)
		self.assertEqual(parse_amount("520.00."), 520)
		self.assertEqual(parse_amount("1.000"), 1000)
		self.assertEqual(parse_amount("1.000,50"), 1000.5)
		self.assertEqual(parse_amount("1,000.50"), 1000.5)
		self.assertEqual(parse_amount("99,5"), 99.5)

	def test_insurance_limit(self):
		messages = ["Shipment can be insured up to 520.00 €."]
		self.assertEqual(self.utils.get_insurance_limit(messages), 520)
		self.assertIsNone(self.utils.get_insurance_limit(["Some other message"]))

	def test_insurance_premium(self):
		price_info = {
			"surcharges": [{"name": "Insurance", "amount": 2.5}, {"name": "Fuel", "amount": 1}],
			"specialSurcharges": None,
		}
		self.assertEqual(self.utils.get_insurance_premium(price_info), 2.5)
		self.assertEqual(self.utils.get_insurance_premium({"surcharges": []}), 0)

	def test_service_dict_insurance_limit(self):
		response = {
			"baseServiceDetails": {
				"id": 1,
				"name": "Express",
				"carrier": "DHL",
				"priceInfo": {"realWeight": 1, "netPrice": 10, "surcharges": []},
			},
			"messages": ["Shipment can be insured up to 520.00 €.\r\n"],
			"isEoriRequired": True,
		}
		service = self.utils.get_service_dict(response, frappe._dict(insurance=1), 1000)
		self.assertEqual(service.insurance_limit, 520)
		self.assertEqual(service.messages, ["Shipment can be insured up to 520.00 €."])
		self.assertEqual(len(service.customs_requirements), 1)

		service = self.utils.get_service_dict(response, frappe._dict(insurance=1), 500)
		self.assertIsNone(service.insurance_limit)

	def test_cash_on_delivery_on_first_parcel(self):
		parcels = [
			{"count": 1, "length": 10, "width": 10, "height": 10, "weight": 1},
			{"count": 2, "length": 10, "width": 10, "height": 10, "weight": 1},
		]
		parcel_list = self.utils.get_parcel_list(parcels, "Goods", 49.9)
		self.assertEqual(parcel_list[0]["cashOnDelivery"]["value"], 49.9)
		self.assertNotIn("cashOnDelivery", parcel_list[1])

	def test_decode_document_data(self):
		self.assertEqual(decode_document_data({"data": [37, 80, 68, 70]}), b"%PDF")
		self.assertEqual(decode_document_data({"dataEncoded": "JVBERg=="}), b"%PDF")
		self.assertIsNone(decode_document_data({}))

	def test_address_lines(self):
		self.assertEqual(get_address_lines("Südfeld 6", None), {"street": "Südfeld 6", "addressInfo1": None})
		self.assertEqual(
			get_address_lines("Henry-Everling Str.6", "Außenla. Kam./Exp - Fleischhacker GmbH"),
			{"street": "Henry-Everling Str.6", "addressInfo1": "Außenla. Kam./Exp - Fleischhacker", "addressInfo2": "GmbH"},
		)
		lines = get_address_lines("c/o Musterfirma Logistik GmbH, Lieferrampe 4", "Gebäude B")
		self.assertEqual(lines["street"], "c/o Musterfirma Logistik GmbH,")
		self.assertEqual(lines["addressInfo1"], "Lieferrampe 4 Gebäude B")
		self.assertTrue(all(len(line or "") <= 35 for line in lines.values()))

	def test_academic_title(self):
		self.assertEqual(get_academic_title("Dr"), "Dr.")
		self.assertEqual(get_academic_title("Prof. Dr."), "Prof. Dr.")
		self.assertIsNone(get_academic_title("Mr"))
		self.assertIsNone(get_academic_title(None))

		contact = frappe._dict(phone="+49123", gender="Male", salutation="Dr", first_name="Alexander")
		self.utils.set_letmeship_specific_fields(contact, frappe._dict(phone="+49123"))
		self.assertEqual((contact.title, contact.first_name), ("MR", "Dr. Alexander"))

	def test_error_message(self):
		self.assertEqual(get_error_message({"errorCode": 400, "errorMessage": "Invalid zip"}), "Invalid zip")
		self.assertEqual(
			get_error_message({"status": {"code": "1", "message": ["Weight too high", ""]}}), "Weight too high"
		)

	def test_unsuitable_service(self):
		response = {
			"baseServiceDetails": {
				"id": 1,
				"name": "Classic",
				"carrier": "DPD",
				"priceInfo": {"realWeight": 129, "netPrice": 28.53},
			},
			"messages": ["Weight exceeded. For this service it is 31.50 kg.<br /> Please enter \"Pallet\"."],
			"cutOffTime": "11:45:00",
		}
		service = self.utils.get_service_dict(response)
		self.assertEqual(len(service.messages), 2)
		self.assertTrue(service.unsuitable)
		self.assertEqual(service.cut_off_time, "11:45")

		response["messages"] = ["Shipment must be booked no later than 11:45 AM!"]
		self.assertFalse(self.utils.get_service_dict(response).unsuitable)
