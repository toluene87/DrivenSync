import easyocr

reader = easyocr.Reader(['en'])

def read_image(image_path):

    results = reader.readtext(image_path)

    text = []

    for result in results:
        text.append(result[1])

    return text


if __name__ == "__main__":

    print(read_image("uploads/test.jpg"))