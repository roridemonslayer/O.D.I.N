from datetime import datetime #python time module 

def get_time() : 
    time_now = datetime.now()
    return time_now.strftime("%I:%M %p")
TIME_TOOL = {
    "type" :"function",
    "function" :{
        "name": "get_time",
        "description": "Get the current time. Always call this when the user asks the time, even if you said a time earlier, because time changes.",
        "parameters":{"type":"object", "properties":{}},
    },

}
def get_date(): 
    date_now = datetime.now()
    return date_now.strftime("%A, %B %d, %Y")
DATE_TOOL = {
    "type": "function", 
    "function" :{
        "name" : "get_date", 
        "description": "Get today's date, including the day of the week, month, day and year. Call this whenever the user asks what day, date, month or year it is.",
        "parameters": {"type": "object", "properties": {}},
    }
}


if __name__ == "__main__":
    print(get_time())