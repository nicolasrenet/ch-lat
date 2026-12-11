from pathlib import Path
import re
import json
import itertools
import base64
from datetime import datetime
import sys 
import io
import numpy as np

# third-party
import jsonschema
from segtformats import segtformats as sgf
from PIL import Image, ImagePath, ImageDraw


def lemmatize( p:Path, suffix='', replacement=''):
    if suffix:
        return re.sub(r'(.+).{}$'.format(suffix), r'\1.{}'.format( replacement ) if replacement else r'\1', str(p))
    return re.sub(r'\..+', f'.{replacement}' if replacement else '' ,  str(p))


class Fsdb:

    def __init__(self, conf ):
        self.config = conf


    def stats(self, flag_suffix=''):
        """ A few stats about this database."""
        
        img_sfx, lines_gt_sfx, lines_pred_sfx, htr_pregt_sfx, htr_gt_sfx = [ self.config[k] for k in ('charter_img_suffix', 
                                    'gt_seg_suffix', 'pred_seg_suffix', 
                                    'pregt_htr_suffix', 'gt_htr_suffix') ]
        # if flat tree, list all images; otherwise list all charters
        all_charters = list(Path(self.config['fsdb_root']).glob('*/*/*/CH.cei.xml')) if not self.config['flat'] else list(Path(self.config['fsdb_root']).glob('*.{}'.format(img_sfx)))
        
        # flat folder (archive_id ignored)
        if self.config['flat']:
            charter_img_paths=list(Path(self.config['fsdb_root']).glob('*.{}'.format(img_sfx)))
        elif self.config['crop']:
            charter_img_paths=list(Path(self.config['fsdb_root']).glob('*/*/*/*.seals.crops/*.{}'.format(img_sfx)))
        else:
            charter_img_paths=list(Path(self.config['fsdb_root']).glob('*/*/*/*.{}'.format(img_sfx)))
        if flag_suffix:
            charter_img_paths = [ p for p in charter_img_paths if Path( lemmatize(p, suffix=img_sfx, replacement=flag_suffix)).exists() ]
            all_charters = charter_img_paths

        current_state = [ 
                ( Path(lemmatize(p, suffix=img_sfx, replacement=lines_pred_sfx )).exists(), Path(lemmatize(p, suffix=img_sfx, replacement=lines_gt_sfx )).exists(),
                  Path(lemmatize(p, suffix=img_sfx, replacement=htr_pregt_sfx )).exists(), Path(lemmatize(p, suffix=img_sfx, replacement=htr_gt_sfx )).exists()) for p in charter_img_paths ]
        report = { "total_charters": len(all_charters), "total_images": len(current_state), 
                "lines_pred_count": len(list(itertools.filterfalse(lambda t: not t[0], current_state))), "lines_gt_count": len(list(itertools.filterfalse(lambda t: not t[1], current_state))),
                "htr_pregt_count": len(list(itertools.filterfalse(lambda t: not t[2], current_state))), "htr_gt_count": len(list(itertools.filterfalse(lambda t: not t[3], current_state)))
                }
        report['lines_pred_ratio']=round(float(report['lines_pred_count']/report['total_images']),2)
        report['lines_gt_ratio']=round(float(report['lines_gt_count']/report['total_images']),2)
        report['htr_pregt_ratio']=round(float(report['htr_pregt_count']/report['total_images']),2)
        report['htr_gt_ratio']=round(float(report['htr_gt_count']/report['total_images']),2)

        return report


    def search(self,  archive_id:str='*', charter_img_id:str='*', suffix:str=None, flag_suffix='') -> list[Path]:
        if suffix is None:
            suffix = self.config['charter_img_suffix']
        if self.config['flat']:
            file_paths=Path(self.config['fsdb_root']).glob('{}.{}'.format(charter_img_id, suffix))
            file_paths = [ fp for fp in file_paths if not flag_suffix or Path( lemmatize( fp, suffix=suffix, replacement=flag_suffix)).exists()]
        elif self.config['crop']:
            file_paths=Path(self.config['fsdb_root']).glob('{}/*/*/*.seals.crops/{}.{}'.format(archive_id, charter_img_id, suffix))
        # flat folder (archive_id ignored)
        else:
            file_paths=Path(self.config['fsdb_root']).glob('{}/*/*/{}.{}'.format(archive_id, charter_img_id, suffix))
        if not file_paths:
            return None
        return list(sorted(file_paths))

    def write_img_metadata(self, data:dict, archive_id:str, charter_img_id:str, suffix=None):
        if suffix is None or suffix==self.config['charter_img_suffix']:
            return {}
        output_filename = self.search( archive_id, charter_img_id )
        if output_filename is None:
            return {}
        output_filename = lemmatize( output_filename[0], suffix=self.config['charter_img_suffix'], replacement=suffix)
        returnValue, outputfile = {}, None
        try:
            outputfile = open(output_filename, 'w')
            print( json.dumps(data, indent=2), file=outputfile)
            outputfile.close()
            returnValue = {'filename': output_filename, 'size': Path(output_filename).stat().st_size }
        except (IOError) as e:
            outputfile.close()
        return returnValue

    def read_img_metadata(self, archive_id:str, charter_img_id:str, suffix=None, checkfirst_suffix=None):
        if suffix is None:
            return {}

        infile, returnValue = None, {}
        # check for existing file with the provided suffix first
        data_path = None
        if checkfirst_suffix:
            data_path = self.search( archive_id, charter_img_id, suffix=checkfirst_suffix)
        if not data_path:
            data_path = self.search( archive_id, charter_img_id, suffix=suffix)
        #print(f"data_path={data_path}")
        if not data_path:
            return {}
        returnValue, _ = sgf.anyseg_to_dict( data_path[0] )
        return returnValue;


    # Generic routines to write auxiliary data
    def write_flags(self, flag_data:dict, archive_id:str, charter_img_id:str, suffix:str):
        return self.write_img_metadata( flag_data, archive_id, charter_img_id, suffix=suffix)#'flags.json')

    def read_flags(self,  archive_id:str, charter_img_id:str, suffix:str):
        return self.read_img_metadata( archive_id, charter_img_id, suffix=suffix)#'flags.json')

    def write_segmentation_file(self,  page_data: dict, archive_id:str, charter_img_id: str)->dict:
        """
        Write segmentation data into a JSON file.

        Args:
            archive_id (str): archive name
            charter_img_id (str): charter atom id
            page_data (dict): a dictionary
                {'image_width': <width>
                 'image_height': <height>,
                 'regions': [ 
                    {'coords': ...,
                     'lines': [{'centerline': [[x1,y1], ...], 'coords': [[x1,y1], ...]}, ...] }]}
            charter_img_id: Image atom id.
        Returns:
            dict: if successful, an object with filename and size; otherwise an empty dictionary.

        """
        width, height = page_data['image_width'], page_data['image_height']
        # Image-wide pseudo-region: change to simply read actual regions 
        page_data.update( {
            'image_filename': Path(page_data['image_filename']).name,
            "type": "centerlines",
            "text_direction": "horizontal-lr",
            #"regions": [ { 'id': 'r0', 'coords': [[0,0],[width-1,0],[width-1,height-1],[0,height-1]] } ],
        })
        page_update={ 'metadata': { 'created': str(datetime.now().isoformat("T", "seconds")), 'creator': 'ch-lat:{}'.format(Path(__file__).name), 'comments': '' }}
        page_update.update( page_data )
        # validate here (! exception on failure)
        if self.config['json_validate']:
            with open( self.config['schema_path'], 'r') as schema_if: 
                jsonschema.validate( instance=page_update, schema=json.load( schema_if ))
        return self.write_img_metadata( page_update, archive_id, charter_img_id, suffix=self.config['gt_seg_suffix'])


    def read_segmentation_file(self, archive_id:str, charter_img_id: str, suffix: str ) -> dict:
        """
        Args:
            archive_id (str): archive name
            charter_img_id (str): charter atom id
            suffix (str): 'lines.gt.json' (GT) or 'lines.pred.json' (prediction).
        Returns:
            dict: a segmentation dictionary.
        """
        return self.read_img_metadata(archive_id, charter_img_id, suffix)

    def get_archives(self, ) -> list[str]:
        """
        Get a list of all archive directories.

        Returns:
            list[str]: a list of archive names.
        """
        archives = list([ p.name for p in Path( self.config['fsdb_root']).glob('*') if p.is_dir() and re.match(r'[A-Z]{2}-[A-Za-z]+', p.name)])
        archives.append('COLLECTIONS')
        return sorted(archives)


    def get_charter_images(self, archive_id:str='') -> tuple[str,dict]:
        """
        For given archive, get a map of all images, with their attributes.

        Args:
            archive_id (str): the name of an archive directory; if empty, the first archive in the list is used.
        Returns:
            tuple[str,dict]: a pair with the archive id passed to the function, as well as a dictionary
                with image ids as keys and a dictionary of image attributes (filename, segmentation data, ...)
                as value. 
        """
        if not archive_id:
            if self.config['flat']:
                archive_id='stand-alone'
            else:
                archive_id = sorted([ p.name for p in Path( self.config['fsdb_root']).glob('*') if p.is_dir() and p.name != '.git'])[0]
        charter_images = []
        #print(list(Path(self.config['fsdb_root']).glob('*.{}'.format( self.config['charter_img_suffix']))))
        # Flat file system, crop-like by default
        if self.config['flat']:
            charter_images = [ { 'id': lemmatize(img.name, suffix=self.config['charter_img_suffix']), 
                                 'archive': archive_id, 
                                 'filename': str(img), 
                                 'gtsegfile': None } 
                                 for img in sorted(Path(self.config['fsdb_root']).glob('*.{}'.format( self.config['charter_img_suffix'])))
                                if not self.config['flag_suffix'] or Path(str(img).replace(self.config['charter_img_suffix'], self.config['flag_suffix'])).exists() ]
        # FSDB file system, crops only
        elif self.config['crop']:
            charter_images = [ {'id': lemmatize(img.name, suffix=self.config['charter_img_suffix']), 'archive': archive_id, 'filename': str(img), 'gtsegfile': None} for img in sorted(Path(self.config['fsdb_root']).glob('{}/*/*/*.seals.crops/*.{}'.format( archive_id, self.config['charter_img_suffix']))) ]
        # FSFB file system, full-page
        else:
            charter_images = [ {'id': lemmatize(img.name, suffix=self.config['charter_img_suffix']), 'archive': archive_id, 'filename': str(img), 'gtsegfile': None} for img in sorted(Path(self.config['fsdb_root']).glob('{}/*/*/*.{}'.format( archive_id, self.config['charter_img_suffix']))) ]

        for number, ch_img in enumerate(charter_images, start=1):
            filepath_stem = lemmatize( Path(ch_img['filename']), suffix=self.config['charter_img_suffix'] )
            ch_img['number']=number
            if self.config['crop']:
                ch_img['charter']=Path(ch_img['filename']).parent.parent.name
            else:
                ch_img['charter']=Path(ch_img['filename']).parent.name

            gt_seg_filename = '{}.{}'.format( filepath_stem, self.config['gt_seg_suffix'])
            if Path( gt_seg_filename ).exists():
                ch_img['hasGTData']=True
            pred_seg_filename = '{}.{}'.format( filepath_stem, self.config['pred_seg_suffix'] )
            if Path( pred_seg_filename ).exists():
                ch_img['hasPredData']=True
        
        return archive_id, charter_images


    def get_image(self, archive_id: str, charter_img_id:str):
        """
        Find an image from the given archive, given its id.

        Args:
            archive_id (str): the name of an archive directory.
            charter_img_id (str): the image id.
        Returns:
            bytes: an array of bytes.
        """
        charter_img_path = self.search( archive_id, charter_img_id )
        if charter_img_path is None:
            return None
        try:
            data = open( charter_img_path[0], 'rb' ).read()
            return data
        except (IOError) as e:
            print("Could not open {}".format( charter_img_path[0]))
            return None


    def read_lines(self, charter_img_id:str, data_type='pregt', polygon_key='coords',  polygon_mask=True):
        """ Read line items, and return line crops with their transcriptions.
        Output:
            tuple[list[list],int}]: a list of line descriptors, as well as the maximum
                width of a line (character length).
        """

        htr_suffix = self.config['gt_htr_suffix'] if data_type=='gt' else self.config['pregt_htr_suffix']
        charter_img_path = self.search( '*', charter_img_id )
        charter_htr_path = self.search( '*', charter_img_id, suffix=htr_suffix)
        issues_path = self.search('*', charter_img_id, suffix=self.config['issues_htr_suffix'])

        if charter_img_path is None or charter_htr_path is None:
            return ([], -1)
        else:
            charter_img_path = charter_img_path[0]
            charter_htr_path = charter_htr_path[0]
        try:
            page_img = Image.open( charter_img_path, 'r')
            page_dict = json.load( open(charter_htr_path, 'r') )
            issues = json.load( open(issues_path[0], 'r')) if issues_path else []
            line_tuples = []
            max_width = 0
            lines = itertools.chain.from_iterable( [ reg['lines'] for reg in page_dict['regions'] if 'lines' in reg ] )
            
            have_issue = { issue['line_id']:True for issue in issues }
            
            for tl in lines:
                baseline_coordinates = [ tuple(pair) for pair in tl['baseline'] ]
                baseline_array = np.array( tl['baseline'])
                baseline_min, baseline_max = np.min( baseline_array, axis=0), np.max( baseline_array, axis=0)
                assert baseline_min.shape == (2,)
               
                polygon_coordinates = [ tuple(pair) for pair in tl[polygon_key]]
                polygon_array = np.array( tl[polygon_key] )
                polygon_min, polygon_max = np.min( polygon_array, axis=0 ), np.max( polygon_array, axis=0 )
                assert polygon_min.shape==(2,)

                # extend the boundaries to the baseline's or polygon's bbox dimensions, whichever is the larger
                offset_xy, extent_xy = np.minimum(baseline_min, polygon_min), np.maximum(baseline_max, polygon_max)
                polygon_transposed = polygon_array - offset_xy # for mask 
                textline_bbox = ( *offset_xy, *extent_xy )
                bbox_width = textline_bbox[2]-textline_bbox[0]
                if bbox_width > max_width: 
                    max_width = bbox_width
                page_img_crop = page_img.crop( textline_bbox )
                #----- polygon mask
                if polygon_mask:
                    gray_box = Image.new( page_img_crop.mode, page_img_crop.size, 0)
                    polygon_mask = Image.new( 'L', page_img_crop.size, 150 )
                    ImageDraw.Draw( polygon_mask ).polygon( [ tuple(pair) for pair in polygon_transposed.tolist()], fill=255)
                    page_img_crop=Image.composite(page_img_crop, gray_box, polygon_mask)
                imgByteArr = io.BytesIO()
                page_img_crop.save( imgByteArr, format='PNG')
                line_tuples.append( [
                    tl['id'], 
                    tl['text'] if 'text' in tl else '', 
                    base64.b64encode(imgByteArr.getvalue()).decode(), 
                    bbox_width,  
                    tl['id'] in have_issue])

            return (line_tuples, max_width) #json.dumps(line_tuples)
        except (IOError) as e:
            print("Could not open{}".format( charter_img_path))
            return ([], -1)

                

    def write_line_transcriptions(self, line_transcriptions, charter_img_id ):
        """
        Export the aligned transcriptions:
        1. Read the segmentation data: GT if exists, otherwise pre-GT
        2. Update the segmentation dictionary with the transcriptions
        3. Save under a new name ('*.htr.gt.json')

        """
        # read htr/segmentation file
        page_htr_dict = self.read_img_metadata('*', charter_img_id, self.config['pregt_htr_suffix'], checkfirst_suffix=self.config['gt_htr_suffix'])
        page_htr_dict["metadata"]["created"] = str(datetime.now().isoformat("T", "seconds"))
        page_htr_dict["metadata"]["comments"] += " + reviewed and exported in Ch-Lat."
        issues = []
        for region in page_htr_dict['regions']:
            new_lines = [] 
            for idx, line in enumerate( region['lines']):
                line_transcription = None
                if line_transcriptions:
                    line_dictionary = line_transcriptions.pop(0)
                    line_id, line_transcription, has_issue = [ line_dictionary[k] for k in ("id", "text", "issue") ]
                    if line_transcription == '--<discard>--':
                        continue
                    new_lines.append( region['lines'][idx] )
                    print(f"W: {line_transcription}, ${has_issue}")
                    new_lines[-1]['text']=line_transcription
                    if has_issue:
                        issues.append( {"line_id": line_id, "desc": '-'}  )
            region['lines']=new_lines 
            if issues:
                self.write_img_metadata( issues, '*', charter_img_id, suffix=self.config['issues_htr_suffix'])
        return self.write_img_metadata( page_htr_dict, '*', charter_img_id, suffix=self.config['gt_htr_suffix'])

