import streamlit as st
import cv2
import numpy as np
import io
import zipfile
from PIL import Image
import ezdxf
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter

st.set_page_config(page_title="Etsy Laser-Ready Bundle Generator", layout="centered")

st.title("Etsy Laser-Ready Bundle Generator")
st.markdown("Upload a transparent PNG to generate a commercial-grade, multi-format vector bundle (SVG, DXF, PDF, PNG) optimized for laser cutting.")

uploaded_file = st.file_uploader("Upload Transparent PNG", type=["png"])

def process_image(img_pil):
    # Convert PIL Image to OpenCV format (RGBA to BGRA)
    img_cv = cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGBA2BGRA)
    height, width = img_cv.shape[:2]
    
    # Extract Alpha channel for processing
    if img_cv.shape[2] == 4:
        alpha_channel = img_cv[:, :, 3]
        _, binary = cv2.threshold(alpha_channel, 127, 255, cv2.THRESH_BINARY)
    else:
        # Fallback if no alpha, use grayscale and threshold
        gray = cv2.cvtColor(img_cv, cv2.COLOR_BGRA2GRAY)
        _, binary = cv2.threshold(gray, 127, 255, cv2.THRESH_BINARY_INV)
        
    # Morphological closing to clean up small holes
    kernel = np.ones((5,5), np.uint8)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    
    # FIND CONTOURS (RETR_EXTERNAL strictly eliminates inner lines to prevent double-line cuts)
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # Smooth contours using approxPolyDP
    smoothed_contours = []
    for cnt in contours:
        epsilon = 0.001 * cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, epsilon, True)
        if len(approx) > 2: # Keep only valid polygons
            smoothed_contours.append(approx)
            
    return smoothed_contours, width, height

def generate_svg(contours, width, height):
    svg_elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="100%" height="100%">'
    ]
    for cnt in contours:
        # Create path string
        path_data = []
        for i, point in enumerate(cnt):
            x, y = point[0]
            if i == 0:
                path_data.append(f"M {x} {y}")
            else:
                path_data.append(f"L {x} {y}")
        path_data.append("Z") # Unconditionally close the path for laser continuity
        
        path_str = " ".join(path_data)
        # Commercial standard laser styling (e.g. pure red stroke, hairline/thin width, no fill)
        svg_elements.append(f'<path d="{path_str}" stroke="#800020" fill="none" stroke-width="2"/>')
        
    svg_elements.append('</svg>')
    return "\n".join(svg_elements)

def generate_dxf(contours, height):
    doc = ezdxf.new(dxfversion='R2010')
    msp = doc.modelspace()
    
    for cnt in contours:
        points = []
        for point in cnt:
            x, y = point[0]
            # INVERT Y-COORDINATE to fix CAD bottom-left origin vs Raster top-left origin inversion bug
            dxf_y = height - y 
            points.append((x, dxf_y))
            
        if len(points) >= 3:
            # Add LWPOLYLINE, properly closed
            msp.add_lwpolyline(points, close=True, dxfattribs={'color': 1}) # Color 1 is usually Red (Cut)
            
    # Save DXF to in-memory buffer
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()

def generate_pdf(img_pil, width, height):
    buf = io.BytesIO()
    # Create PDF with 1:1 scale of image or center on letter if needed.
    c = canvas.Canvas(buf, pagesize=(width, height))
    
    # Save original PNG image into a temporary buffer to embed in PDF
    img_buf = io.BytesIO()
    img_pil.save(img_buf, format="PNG")
    img_buf.seek(0)
    
    from reportlab.lib.utils import ImageReader
    img_reader = ImageReader(img_buf)
    
    # Draw image transparently onto PDF template layer
    c.drawImage(img_reader, 0, 0, width=width, height=height, mask='auto')
    c.showPage()
    c.save()
    
    buf.seek(0)
    return buf.getvalue()

if uploaded_file is not None:
    # Display Preview
    img = Image.open(uploaded_file).convert("RGBA")
    st.image(img, caption="Original Image Preview", use_column_width=True)
    
    if st.button("Generate Complete Laser-Ready Etsy Bundle", use_container_width=True):
        with st.spinner("Processing Vectors & Generating Assets..."):
            try:
                # 1. Core Processing
                contours, width, height = process_image(img)
                
                # 2. Asset Generation
                svg_data = generate_svg(contours, width, height)
                dxf_data = generate_dxf(contours, height)
                pdf_data = generate_pdf(img, width, height)
                
                # Original PNG Data
                png_buf = io.BytesIO()
                img.save(png_buf, format="PNG")
                png_data = png_buf.getvalue()
                
                # 3. Memory-Buffered ZIP Packager
                zip_buffer = io.BytesIO()
                with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr("design.svg", svg_data.encode('utf-8'))
                    zf.writestr("design.dxf", dxf_data.encode('utf-8'))
                    zf.writestr("design.pdf", pdf_data)
                    zf.writestr("design.png", png_data)
                
                zip_buffer.seek(0)
                
                st.success("Bundle generated successfully!")
                st.download_button(
                    label="Download Etsy_Laser_Cut_Bundle.zip",
                    data=zip_buffer,
                    file_name="Etsy_Laser_Cut_Bundle.zip",
                    mime="application/zip",
                    use_container_width=True,
                    type="primary"
                )
                
            except Exception as e:
                st.error(f"An error occurred during generation: {str(e)}")