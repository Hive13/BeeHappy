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

  # Get raw POST data to send back to PayPal for verification.
  # The .get_data() method returns a bytes object with the raw POST data. Paypal's
  # IPN verification endpoint requires the encoding and order of the parameters to be preserved.
  ipn_raw_request = request.get_data()

  # Capture IPN request parameters to a dictionary for further processing later.
  ipn_request = request.form.to_dict()

  # Construct the verification request back to PayPal
  # Caution: ensure PAYPAL_IPN_ENDPOINT is set correctly in the bhapi configuration when running in production
  paypal_verify_url = current_app.config["PAYPAL_IPN_ENDPOINT"]

  # PayPal requires the verbatim incoming POST message to have "&cmd=_notify-validate" appended.
  # Doing this with a byte string so they can be easily concatenated
  verify_params = ipn_raw_request + b"&cmd=_notify-validate"

  # Verification request headers
  verify_headers = {
    "Content-Type": "application/x-www-form-urlencoded",
    "User-Agent": f"{app_meta.app_short_name}/{app_meta.app_version}"
  }

  # Send the IPN verification with headers and the POST body decoded to UTF-8
  verify_response = requests.post(paypal_verify_url, headers=verify_headers, data=verify_params.decode(encoding="utf-8"))

  # Check the verification results
  if verify_response.text == "VERIFIED":
    # Verification was successful
    current_app.logger.info("PayPal IPN verification successful")

    # Construct a new IPNMessage
    # See src/bhapi/model/__init__.py for class definitions
    new_ipn_message = IPNMessage(
      txn_id=ipn_request["txn_id"],
      payer_email=ipn_request["payer_email"],
      raw=json.dumps(ipn_request)
    )

    try:
      # Add the new IPNMessage object to the current SQLAlchemy ORM session
      fsa.session.add(new_ipn_message)

      # Call the process() method on the object. This will kick off further processing of the 
      # IPN message.
      # Todo, obviously.
      
      # new_ipn_message.process()
    except:
      # Roll back the database transaction if there's an error
      fsa.session.rollback()
      raise
    else:
      # Commit the database transaction and return a blank 200 response to PayPal
      fsa.session.commit()
      return ""
    
  else:
    # PayPal IPN verification failed. Return a 400 error, PayPal will try again.
    current_app.logger.warning("PayPal IPN verification failed")
    abort(400)



