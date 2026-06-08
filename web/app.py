from flask import Flask, request, jsonify, Response
from flask_restful import abort, Api, Resource
from pymongo import MongoClient
import bcrypt
import numpy as np
import requests
import json

from keras.applications import InceptionV3
from keras.applications.inception_v3 import preprocess_input
from keras.applications import imagenet_utils   
from keras.preprocessing.image import img_to_array #tensorflow.keras.... is not working
from PIL import Image
from io import BytesIO



app = Flask(__name__)
api = Api(app)

#loading pre trained model from imagenet
pretrained_model = InceptionV3(weights='imagenet')

client = MongoClient("mongodb://db:27017")
db = client.imagesData
usersData = db["usersData"]

def get_credencials(postedData):
    try:
        return postedData["username"], postedData["password"]
    except KeyError as e:
        abort(400, message=f'Missing value: {e.args[0]}', status_code=302)

def user_existing(username):
    existing_user = usersData.find_one({"username":username})
    if existing_user:
        return existing_user
    else:
        return False
    
def test_pw(password, existing_user):
    hash_pw = bcrypt.hashpw(password.encode('utf-8'), existing_user['password'])
    if hash_pw == existing_user['password']:
        return True
    else:
        return False

def adm_test(postedData):
    try:
        username = postedData["username"]
        adm_pw = postedData["adm_pw"]
        refill_amount = int(postedData['refill'])
    except KeyError as e:
        abort(400, message=f'Missing value: {e.args[0]}')
    except ValueError:
        abort(400, message='refill is supposed to be a int')
    
    correct_pw = 'Life is a divine comedy'
    if not adm_pw == correct_pw:
        abort(400, message='Incorrect adm_pw')
    else:
        adm_pw = True
    
    if not user_existing(username):
        abort(400, message='Invalid username')
    else:
        return username, refill_amount

    

class Register(Resource):
    def post(self):
        postedData = request.get_json()
        username, posted_pw = get_credencials(postedData)

        existing_user = user_existing(username)

        if existing_user:
            abort(400, message='Username already taken', status_code=301)
        
        hashed_pw = bcrypt.hashpw(posted_pw.encode("utf-8"), bcrypt.gensalt())

        create_user = usersData.insert_one({
            "username" : username,
            "password" : hashed_pw,
            "tokens" : 4
        })

        return jsonify(message='User registrated in the API sucessfully', tokens_available=4, status_code=200)
    

class Classify(Resource):
    def post(self):
        postedData = request.get_json()
        username, posted_pw = get_credencials(postedData)
        try:
            url = postedData["url"]
        except KeyError:
            abort(400, message='Missing value: url')
        existing_user = user_existing(username)

        if not existing_user:
            abort(400, message='Invalid username')
        
        if not test_pw(posted_pw, existing_user):
            abort(400, message='Invalid password')
        
        owned_tokens = existing_user['tokens']

        if owned_tokens <= 0:
            abort(400, message='Not enough tokens to execute request')

        #load image
        response = requests.get(url) #downloanding image from url
        img = Image.open(BytesIO(response.content)) #image data beeing stored in the Bytes object

        #preprocess image
        img = img.resize((299,299))
        img_array = img_to_array(img) #converting to numpy array
        img_array = np.expand_dims(img_array, axis=0) #adds a new dimension in the beggining of the array
        img_array = preprocess_input(img_array)

        #make prediction
        prediction = pretrained_model.predict(img_array)
        actual_prediction = imagenet_utils.decode_predictions(prediction, top=5)

        animals = {pred[1] : f"{format(float(pred[2]*100), '.2f')}%" for pred in actual_prediction[0]}
        
        sorted_list = sorted(animals.items(), key=lambda item: float(item[1].strip("%")), reverse=True)
        sorted_json = dict(sorted_list)
        usersData.update_one({"username":username}, {"$inc":{"tokens":-1}})
        return Response(json.dumps(sorted_json))

class Refill(Resource):
    def post(self):
        postedData = request.get_json()
        username, refill_amount = adm_test(postedData)
        usersData.update_one({"username":username}, {"$inc":{"tokens":refill_amount}})
        return jsonify(message='Tokens refilled with sucess', amount_refilled=refill_amount, status_code=200)



api.add_resource(Register, '/register')
api.add_resource(Classify, '/classify')
api.add_resource(Refill, '/refill')


if __name__ == '__main__':
    app.run(host='0.0.0.0', debug=True)

       
    

        

