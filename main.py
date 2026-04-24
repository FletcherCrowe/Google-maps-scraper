import pyautogui
import time
time.sleep(2)
def ImageStuff():
    pyautogui.screenshot('img.png',region=[(1920-1808),(1080-800),468,700]) 
ImageStuff()