from flask import g, url_for, session, current_app, request, abort

# Requests module needed to send callback to PayPal
import requests

import json

import sqlalchemy as sa
from bhapi import fsa

from bhapi.paypal import bp
from bhapi import app_meta
from bhapi.model import *

# PayPal IPN Listener
# Enforces the POST method
@bp.route("/ipn", methods=["POST"])
def paypal_ipn():
  # Log entry into PayPal IPN processing
  current_app.logger.debug("Entered paypal_ipn")

  # Bail if content_length is over 1 MB
  if request.content_length > 1048576:
    current_app.logger.warning("PayPal IPN request was too large, aborting with HTTP 413")
    # Return HTTP 413 Content Too Large
    abort(413)

  # Get raw POST data to send back to PayPal for verification
  ipn_raw_request = request.get_data()

  # Capture IPN request parameters
  ipn_request = request.form.to_dict()

  # Construct the verification request back to PayPal
  # Caution: ensure PAYPAL_IPN_ENDPOINT is set correctly in the bhapi configuration when running in production
  paypal_verify_url = current_app.config["PAYPAL_IPN_ENDPOINT"]

  verify_params = ipn_raw_request + b"&cmd=_notify-validate"

  # Verification request headers
  verify_headers = {
    "Content-Type": "application/x-www-form-urlencoded",
    "User-Agent": f"{app_meta.app_short_name}/{app_meta.app_version}"
  }

  # Send the IPN verification
  verify_response = requests.post(paypal_verify_url, headers=verify_headers, data=verify_params.decode())

  # Check the verification results
  if verify_response.text == "VERIFIED":
    # Verification was successful
    current_app.logger.info("PayPal IPN verification successful")

    # Construct a new IPNMessage
    new_ipn_message = IPNMessage(
      txn_id=ipn_request["txn_id"],
      payer_email=ipn_request["payer_email"],
      raw=json.dumps(ipn_request)
    )

    try:
      fsa.session.add(new_ipn_message)
    except:
      fsa.session.rollback()
      raise
    else:
      fsa.session.commit()
      return ""
    
  else:
    # PayPal IPN verification failed
    current_app.logger.warning("PayPal IPN verification failed")
    abort(400)



