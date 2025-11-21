from dotenv import load_dotenv
from imagekitio import ImageKit
from imagekitio.models.UploadFileRequestOptions import UploadFileRequestOptions
import os

load_dotenv()

# initialize a single ImageKit client instance exported as `imageKit`
imageKit = ImageKit(
    private_key=os.getenv("IMAGE_PRIVATE_KEY"),
    public_key=os.getenv("IMAGE_PUBLIC_KEY"),
    url_endpoint=os.getenv("IMAGE_URL"),
)


